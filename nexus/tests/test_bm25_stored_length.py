"""BM25 통계를 싸게 얻는 방법 (SPEC-nexus-bm25-stored-length §7).

⛔ **왜 이 검사가 있나.** 처음 구현은 요청마다 볼 수 있는 청크의 tsvector 를 전부 풀어 길이·`N`·`df`
를 셌고, 라이브에서 키워드 경로 p95 가 149~189 ms 늘어 Unit 2 가 멈췄다(2026-12-09). 지금은 길이를
트리거가 채우는 `chunks.tsv_len` 에서 읽고, `df` 를 일치한 행에서 센다. 이 파일은 그 지름길이
**점수를 바꾸지 않는다**는 것을 지킨다 — 트리거가 길이를 어긋나게 두지 않고, 일치한 행에서 센 `df`
가 볼 수 있는 행 전체에서 센 것과 같고(토큰이 구로 갈리는 경우 포함), 문장이 맞춤 계획으로 돈다.
점수 식 자체는 `test_keyword_bm25_scoring.py` 가 지킨다.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest
import yaml

from nexus import db
from nexus.search import hybrid
from tests.test_keyword_bm25_scoring import T, _load, _parse_tsvector, _reference

MIGRATION = Path(__file__).parents[1] / "migrations" / "057_chunk_tsv_len.sql"

# ---------------------------------------------------------------- DB 없이


def _label_query_texts() -> list[str]:
    texts: set[str] = set()
    for f in (Path(__file__).parent / "eval").rglob("*.yaml"):
        if "local" in f.parts:
            continue
        try:
            stack = [yaml.safe_load(f.read_text(encoding="utf-8"))]
        except yaml.YAMLError:
            continue
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                for k, v in x.items():
                    if k in ("query", "question", "text") and isinstance(v, str):
                        texts.add(v)
                    else:
                        stack.append(v)
            elif isinstance(x, list):
                texts.update(v for v in x if isinstance(v, str))
                stack.extend(v for v in x if not isinstance(v, str))
    return sorted(texts)


def test_the_tsquery_builder_is_a_plain_or_of_quoted_tokens():
    """`df` 를 일치한 행에서 세도 되는 근거는 tsquery 가 **따옴표 친 토큰의 OR 뿐**이라는 것이다
    (SPEC §3.3). 접두 일치(`:*`)·AND·부정이 들어오면 그 근거가 깨진다 — 빌더가 바뀌면 여기서 멈춘다.
    라벨 세트의 모든 질의를 실제 토크나이저로 돌린다."""
    from nexus.index.bm25 import active_tokenizer, tokens_to_tsquery

    operand = r"'(?:[^']|'')*'"
    shape = re.compile(rf"^{operand}(?: \| {operand})*$")
    texts = _label_query_texts()
    assert len(texts) >= 60, len(texts)
    for text in texts:
        tsq = tokens_to_tsquery(active_tokenizer().tokenize(text))
        assert tsq == "" or shape.match(tsq), (text, tsq)


def test_the_migration_is_idempotent_and_keeps_the_column_closed():
    sql = MIGRATION.read_text(encoding="utf-8")
    for needle in ("CREATE OR REPLACE FUNCTION tsvector_tf_sum", "ADD COLUMN IF NOT EXISTS tsv_len",
                   "DROP TRIGGER IF EXISTS chunks_tsv_len",
                   "BEFORE INSERT OR UPDATE OF tsvector_ko, tsv_len",
                   "SET NOT NULL", "SET DEFAULT 0"):
        assert needle in sql, needle
    assert "GENERATED" not in sql  # 생성 열은 테이블을 다시 쓰고 ivfflat 을 재학습시킨다(§3.1)


# ---------------------------------------------------------------- DB


async def _len_of(con, rid: str) -> tuple[int, int]:
    r = await con.fetchrow("SELECT tsv_len, tsvector_ko::text AS tsv FROM chunks WHERE rid=$1", rid)
    expected = sum(_parse_tsvector(r["tsv"]).values()) if r["tsv"] else 0
    return r["tsv_len"], expected


@pytest.mark.integration
async def test_the_trigger_keeps_the_length_equal_to_the_tsvector(clean_db, db_pool):
    db._pool = db_pool
    await _load(db_pool)
    async with db_pool.acquire() as con:
        got, want = await _len_of(con, "c4")
        assert got == want > 0, (got, want)

        await con.execute("UPDATE chunks SET tsvector_ko = to_tsvector('simple', 'a b b c') "
                          "WHERE rid='c4'")
        assert await _len_of(con, "c4") == (4, 4)

        await con.execute("UPDATE chunks SET tsv_len = 999 WHERE rid='c4'")
        assert await _len_of(con, "c4") == (4, 4)  # 직접 쓴 값은 덮어쓴다

        await con.execute("UPDATE chunks SET chunk_text = 'x' WHERE rid='c4'")
        assert await _len_of(con, "c4") == (4, 4)

        await con.execute("UPDATE chunks SET tsvector_ko = NULL WHERE rid='c4'")
        assert await _len_of(con, "c4") == (0, 0)


@pytest.mark.integration
async def test_the_backfill_repairs_every_row_and_can_run_twice(clean_db, db_pool):
    db._pool = db_pool
    await _load(db_pool)
    sql = MIGRATION.read_text(encoding="utf-8")
    async with db_pool.acquire() as con:
        await con.execute("ALTER TABLE chunks DISABLE TRIGGER chunks_tsv_len")
        try:
            await con.execute("UPDATE chunks SET tsv_len = 0")
        finally:
            await con.execute("ALTER TABLE chunks ENABLE TRIGGER chunks_tsv_len")
        for _ in range(2):
            async with con.transaction():
                await con.execute(sql)
            bad = await con.fetchval(
                "SELECT count(*) FROM chunks WHERE tsv_len <> tsvector_tf_sum(tsvector_ko)")
            assert bad == 0
        assert await con.fetchval("SELECT count(*) FROM chunks WHERE tsv_len = 0") == 0


@pytest.mark.integration
async def test_the_average_length_is_not_truncated(clean_db, db_pool):
    """정수 나눗셈이면 평균 길이의 소수부가 잘린다. 픽스처의 길이 합이 청크 수로 나누어떨어지지
    않음을 먼저 확인하고, 점수가 정확한 몫으로 계산한 참조와 같음을 본다."""
    db._pool = db_pool
    await _load(db_pool)
    async with db_pool.acquire() as con:
        total, n = await con.fetchrow(
            "SELECT sum(tsv_len), count(*) FROM chunks WHERE tenant=$1", T)
    assert total % n != 0, (total, n)
    hits, _ = await hybrid._bm25_search("결제 정책", T, "INTERNAL", 50, scoring="bm25")
    ref = await _reference(db_pool, "결제 정책")
    for h in hits:
        assert abs(h.score - ref[h.rid]) < 1e-9, (h.rid, h.score, ref[h.rid])


@pytest.mark.integration
async def test_df_counts_rows_a_split_token_does_not_match(clean_db, db_pool, monkeypatch):
    """`'foo-bar'` 는 `to_tsquery` 에서 구(`'foo-bar' <-> 'foo' <-> 'bar'`)가 된다. `foo` 만 가진 행은
    일치하지 않지만 `foo` 의 `df` 에는 들어가야 한다 — 일치한 행에서만 세면 1, 볼 수 있는 행 전체로는
    2 다(SPEC §3.3). 점수가 전체로 센 참조와 같아야 하고, 일치한 행만 센 값과는 달라야 한다."""
    db._pool = db_pool
    rows = [("h1", "e1", "INTERNAL", "markdown", "x"), ("h2", "e2", "INTERNAL", "markdown", "x"),
            ("h3", "e3", "INTERNAL", "markdown", "x")]
    await _load(db_pool, rows)
    texts = {"h1": "foo-bar 설명 설명", "h2": "foo 단독 문서", "h3": "설명 기타"}
    async with db_pool.acquire() as con:
        for rid, text in texts.items():
            await con.execute("UPDATE chunks SET tsvector_ko = to_tsvector('simple', $2) "
                              "WHERE rid=$1", rid, text)
        tsv = {r["rid"]: _parse_tsvector(r["tsv"]) for r in await con.fetch(
            "SELECT rid, tsvector_ko::text AS tsv FROM chunks WHERE tenant=$1", T)}
        terms = {r["l"] for r in await con.fetch(
            "SELECT DISTINCT lexeme AS l FROM unnest(to_tsvector('simple', 'foo-bar 설명'))")}
    assert {"foo-bar", "foo", "bar", "설명"} <= terms

    class _Fixed:
        def tokenize(self, _text):
            return ["foo-bar", "설명"]

    monkeypatch.setattr(hybrid, "active_tokenizer", lambda: _Fixed())
    hits, _ = await hybrid._bm25_search("ignored", T, "INTERNAL", 50, scoring="bm25")
    assert {h.rid for h in hits} == {"h1", "h3"}  # h2 는 일치하지 않는다

    def score(rid, df):
        n, avg = len(tsv), sum(sum(t.values()) for t in tsv.values()) / len(tsv)
        ln, s = sum(tsv[rid].values()), 0.0
        for w in terms:
            f = tsv[rid].get(w, 0)
            if f:
                s += math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5)) * f * 2.2 / (
                    f + 1.2 * (1 - 0.75 + 0.75 * ln / avg))
        return s

    full = {w: sum(1 for t in tsv.values() if w in t) for w in terms}
    matched_only = {w: sum(1 for r in ("h1", "h3") if w in tsv[r]) for w in terms}
    assert full["foo"] == 2 and matched_only["foo"] == 1
    for h in hits:
        assert abs(h.score - score(h.rid, full)) < 1e-9, (h.rid, h.score, score(h.rid, full))
    h1 = next(h for h in hits if h.rid == "h1")
    assert abs(h1.score - score("h1", matched_only)) > 1e-6


@pytest.mark.integration
async def test_the_statement_runs_with_a_custom_plan_and_does_not_leak(clean_db, db_pool,
                                                                         monkeypatch):
    """asyncpg 가 prepare 한 문장을 PostgreSQL 이 일반 계획으로 바꾸면 이 문장은 수 초까지 느려졌다
    (SPEC §3.4). 같은 트랜잭션 안에서 설정을 읽어 맞춤 계획인지 보고, 그 설정이 풀의 연결에
    남지 않는지(`SET LOCAL`) 본다."""
    db._pool = db_pool
    await _load(db_pool)
    seen: list[str] = []

    class _Conn:
        def __init__(self, con):
            self._con = con

        def __getattr__(self, name):
            return getattr(self._con, name)

        async def fetch(self, sql, *args):
            rows = await self._con.fetch(sql, *args)
            seen.extend(r["plan_mode"] for r in rows)
            return rows

    class _Acquire:
        def __init__(self, pool):
            self._cm = pool.acquire()

        async def __aenter__(self):
            return _Conn(await self._cm.__aenter__())

        async def __aexit__(self, *exc):
            return await self._cm.__aexit__(*exc)

    class _Pool:
        def acquire(self):
            return _Acquire(db_pool)

    async def fake_pool():
        return _Pool()

    db._pool = db_pool
    monkeypatch.setattr(db, "get_pool", fake_pool)
    for _ in range(8):  # 일반 계획 전환은 다섯 번째 실행 뒤에 일어날 수 있다
        hits, _ = await hybrid._bm25_search("결제 환불", T, "INTERNAL", 10, scoring="bm25")
        assert hits
    assert seen and set(seen) == {"force_custom_plan"}, set(seen)
    async with db_pool.acquire() as con:
        assert await con.fetchval("SHOW plan_cache_mode") == "auto"
