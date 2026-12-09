"""키워드 경로의 Okapi BM25 정렬 (SPEC-nexus-bm25-okapi-scoring §7).

⛔ **왜 이 검사가 있나.** `ts_rank_cd` 는 커버 밀도라 IDF 가 없다 — 흔한 토큰과 드문 토큰이 같은
무게다. 2026-12-09 분해 측정에서 khala 가 지는 원인이 이것 하나였고, 같은 mecab 토큰으로 정렬만
BM25 로 바꾸자 MRR@5 가 0.783 → 0.847 이 됐다. 이 파일은 그 정렬이 **하니스와 같은 식으로**
계산되고, **보이지 않는 문서가 점수에 새지 않고**, 기본값이 오늘과 같다는 것을 지킨다.
"""

from __future__ import annotations

import math
import re

import pytest

from nexus import db
from nexus.search import hybrid
from nexus.search.spans import SCORE_KIND, SpanSet

# ---------------------------------------------------------------- DB 없이


def test_the_default_is_ts_rank_cd_and_unknown_values_are_refused():
    assert hybrid.keyword_scoring({}) == "ts_rank_cd"
    assert hybrid.keyword_scoring(None) == "ts_rank_cd"
    assert hybrid.keyword_scoring({"keyword_scoring": "bm25"}) == "bm25"
    with pytest.raises(ValueError):
        hybrid.keyword_scoring({"keyword_scoring": "okapi"})


def test_the_shipped_config_does_not_set_the_key():
    """Unit 1 은 `config.yaml` 에 키를 넣지 않는다 — 넣으면 기본값이어도 `search_fingerprint`
    가 바뀌어 카나리가 변화를 본다(SPEC §3.4). 켜는 것은 Unit 2 의 일이다."""
    from nexus.config import load_config

    assert "keyword_scoring" not in (load_config().get("search") or {})


def test_the_parameters_are_the_measured_ones():
    assert (hybrid.BM25_K1, hybrid.BM25_B) == (1.2, 0.75)


def test_a_leg_span_records_the_scale_it_was_given():
    spans = SpanSet(max_candidates=10)
    default = spans.add_leg(channel="original", leg="bm25", candidates=[])
    okapi = spans.add_leg(channel="original", leg="bm25", candidates=[], score_kind="bm25")
    assert default.score_kind == SCORE_KIND["bm25"] == "ts_rank_cd"
    assert okapi.score_kind == "bm25"
    with pytest.raises(ValueError):
        spans.add_leg(channel="original", leg="bm25", candidates=[], score_kind="okapi")


def test_the_storage_constraint_accepts_bm25():
    """span 의 `score_kind` 제약이 `bm25` 를 받는다 — 코드가 쓰는 값을 저장이 거부하면 캡처가
    켜진 요청에서만 터진다."""
    from pathlib import Path

    sql = (Path(__file__).parents[1] / "migrations" / "056_span_score_kind_bm25.sql").read_text(
        encoding="utf-8")
    assert "'bm25'" in sql and "span_score_kind_known" in sql


async def test_the_default_call_is_unchanged(monkeypatch):
    """기본값이면 `hybrid_search` 는 `_bm25_search` 에 `scoring` 을 **넘기지 않는다** — 기본 경로의
    호출이 오늘과 글자 그대로 같다. 켜면 넘긴다."""
    seen: list[dict] = []

    async def spy(query, tenant, clearance, top_k=20, **kw):
        seen.append(kw)
        return [], 0.0

    monkeypatch.setattr(hybrid, "_bm25_search", spy)
    await hybrid.hybrid_search("결제", "acme", "INTERNAL", route="keyword_only", config={})
    await hybrid.hybrid_search("결제", "acme", "INTERNAL", route="keyword_only",
                               config={"search": {"keyword_scoring": "bm25"}})
    assert "scoring" not in seen[0]
    assert seen[1]["scoring"] == "bm25"


# ---------------------------------------------------------------- DB

T = "acme_bm25"

#: (rid, doc_rid, classification, doc_type, text). rid 순서가 일부러 흔한 토큰 쪽을 앞에 둔다 —
#: `ts_rank_cd` 는 두 행을 같은 점수로 보고 rid 로 깨므로 흔한 쪽이 먼저다.
_ROWS = [
    ("c1_common", "d1", "INTERNAL", "markdown", "결제 안내"),
    ("c2_rare", "d2", "INTERNAL", "markdown", "환불 안내"),
    ("c3", "d3", "INTERNAL", "markdown", "결제 정책 요약"),
    ("c4", "d4", "INTERNAL", "markdown", "결제 수단 목록 결제"),
    ("c5", "d5", "INTERNAL", "faq", "결제 오류 대응"),
    ("c6", "d6", "INTERNAL", "markdown", "배송 일정"),
]


async def _load(pool, rows=_ROWS):
    from nexus.index.bm25 import index_chunk_bm25

    class _C:
        def __init__(self, text):
            self.chunk_text, self.section_path, self.context_prefix = text, "root", None

    async with pool.acquire() as con:
        for rid, doc, cls, dtype, text in rows:
            await con.execute(
                "INSERT INTO documents (rid, tenant, source_uri, hash, title, status, doc_type, "
                "classification) VALUES ($1,$2,$3,'h',$1,'active',$4,$5::classification_level) "
                "ON CONFLICT (rid) DO NOTHING",
                doc, T, f"seed:{doc}.md", dtype, cls)
            await con.execute(
                "INSERT INTO chunks (rid, tenant, source_uri, doc_rid, section_path, chunk_text, "
                "classification) VALUES ($1,$2,$3,$4,'root',$5,$6::classification_level)",
                rid, T, f"seed:{doc}.md", doc, text, cls)
    for rid, _doc, _cls, _dtype, text in rows:
        assert await index_chunk_bm25(rid, _C(text))


def _parse_tsvector(text: str) -> dict[str, int]:
    """`tsvector::text` → {어휘소: 위치 수}. 위치 없이 저장된 어휘소는 1 — 하니스와 같은 정의."""
    tf = {}
    for m in re.finditer(r"'((?:[^']|'')*)'(?::([0-9A-D,]+))?", text):
        tf[m.group(1).replace("''", "'")] = len(m.group(2).split(",")) if m.group(2) else 1
    return tf


async def _reference(pool, query: str, clearance: str = "INTERNAL") -> dict[str, float]:
    """§3.1 의 식을 Python 으로 — 볼 수 있는 행으로 통계를 센다."""
    from nexus.index.bm25 import active_tokenizer

    order = {"PUBLIC": 0, "INTERNAL": 1, "RESTRICTED": 2}
    async with pool.acquire() as con:
        rows = await con.fetch(
            "SELECT rid, classification::text AS cls, tsvector_ko::text AS tsv FROM chunks "
            "WHERE tenant=$1 AND status='active' AND NOT is_quarantined", T)
        terms = {r["lexeme"] for r in await con.fetch(
            "SELECT DISTINCT lexeme FROM unnest(to_tsvector('simple', $1))",
            " ".join(active_tokenizer().tokenize(query)))}
    vis = {r["rid"]: _parse_tsvector(r["tsv"]) for r in rows
           if order[r["cls"]] <= order[clearance]}
    n = len(vis)
    avg = sum(sum(t.values()) for t in vis.values()) / n
    df = {w: sum(1 for t in vis.values() if w in t) for w in terms}
    out = {}
    for rid, tf in vis.items():
        s = 0.0
        for w in terms:
            f = tf.get(w, 0)
            if f:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                ln = sum(tf.values())
                s += idf * f * (hybrid.BM25_K1 + 1) / (
                    f + hybrid.BM25_K1 * (1 - hybrid.BM25_B + hybrid.BM25_B * ln / avg))
        if s:
            out[rid] = s
    return out


@pytest.mark.integration
async def test_the_rare_term_outranks_the_common_one(clean_db, db_pool):
    db._pool = db_pool
    await _load(db_pool)
    cd, _ = await hybrid._bm25_search("결제 환불", T, "INTERNAL", 10)
    okapi, _ = await hybrid._bm25_search("결제 환불", T, "INTERNAL", 10, scoring="bm25")
    cd_order = [h.rid for h in cd if h.rid in ("c1_common", "c2_rare")]
    okapi_order = [h.rid for h in okapi if h.rid in ("c1_common", "c2_rare")]
    assert cd_order == ["c1_common", "c2_rare"], cd_order
    assert okapi_order == ["c2_rare", "c1_common"], okapi_order


@pytest.mark.integration
async def test_sql_scores_equal_the_reference(clean_db, db_pool):
    db._pool = db_pool
    await _load(db_pool)
    for q in ("결제 환불", "결제 정책", "배송 결제 오류"):
        hits, _ = await hybrid._bm25_search(q, T, "INTERNAL", 50, scoring="bm25")
        ref = await _reference(db_pool, q)
        assert {h.rid for h in hits} == set(ref), q
        for h in hits:
            assert abs(h.score - ref[h.rid]) < 1e-9, (q, h.rid, h.score, ref[h.rid])
            assert h.score > 0, (q, h.rid)


@pytest.mark.integration
async def test_a_chunk_above_clearance_does_not_move_visible_scores(clean_db, db_pool):
    db._pool = db_pool
    await _load(db_pool)
    before, _ = await hybrid._bm25_search("결제 환불", T, "INTERNAL", 50, scoring="bm25")
    await _load(db_pool, [("c9_secret", "d9", "RESTRICTED", "markdown", "환불 환불 결제 기밀")])
    after, _ = await hybrid._bm25_search("결제 환불", T, "INTERNAL", 50, scoring="bm25")
    assert [(h.rid, h.score) for h in after] == [(h.rid, h.score) for h in before]
    seen_by_restricted, _ = await hybrid._bm25_search("결제 환불", T, "RESTRICTED", 50,
                                                      scoring="bm25")
    assert "c9_secret" in {h.rid for h in seen_by_restricted}


@pytest.mark.integration
async def test_filters_do_not_change_the_score_of_a_surviving_row(clean_db, db_pool):
    db._pool = db_pool
    await _load(db_pool)
    full, _ = await hybrid._bm25_search("결제 오류", T, "INTERNAL", 50, scoring="bm25")
    kept, _ = await hybrid._bm25_search("결제 오류", T, "INTERNAL", 50, scoring="bm25",
                                        exclude_doc_types=("faq",))
    assert "c5" in {h.rid for h in full} and "c5" not in {h.rid for h in kept}
    full_scores = {h.rid: h.score for h in full}
    for h in kept:
        assert h.score == full_scores[h.rid]


@pytest.mark.integration
async def test_both_modes_match_the_same_rows_and_report_the_same_top(clean_db, db_pool):
    """일치 행과 둘째 반환값(신뢰도 입력)은 모드와 무관하다. 기본 모드는 오늘의 SQL 과 같은
    행·점수를 낸다."""
    db._pool = db_pool
    await _load(db_pool)
    from nexus.index.bm25 import active_tokenizer, tokens_to_tsquery

    for q in ("결제 환불", "결제 수단", "배송", "없는말"):
        cd, cd_top = await hybrid._bm25_search(q, T, "INTERNAL", 50)
        okapi, okapi_top = await hybrid._bm25_search(q, T, "INTERNAL", 50, scoring="bm25")
        assert {h.rid for h in cd} == {h.rid for h in okapi}, q
        assert cd_top == okapi_top, q
        tsq = tokens_to_tsquery(active_tokenizer().tokenize(q))
        if not tsq:
            continue
        async with db_pool.acquire() as con:
            direct = await con.fetch(
                "SELECT rid, ts_rank_cd(tsvector_ko, to_tsquery('simple',$1), $2) AS s FROM chunks "
                "WHERE tenant=$3 AND tsvector_ko @@ to_tsquery('simple',$1) ORDER BY s DESC, rid",
                tsq, hybrid.BM25_LENGTH_NORMALIZATION, T)
        assert [(h.rid, h.score) for h in cd] == [(r["rid"], float(r["s"])) for r in direct], q
