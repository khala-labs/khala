"""이어 묻기 refs 를 **진짜 Postgres 에서** 지금 정책으로 다시 가져온다
(SPEC-nexus-followup-answer-reference §5 I4).

토큰이 가리킨 청크라도 지금 격리됐거나 · 비활성이거나 · 등급이 올랐거나 · 범위 밖이거나 ·
제외된 종류면 오지 않는다. 경우마다 하나씩 깨뜨린다.
"""

from __future__ import annotations

import pytest

from nexus.search.section_fill import fill_for_chunks

pytestmark = [pytest.mark.db]

_TENANT = "followup_refs_test"
_OTHER = "followup_refs_other"


async def _chunk(con, tenant: str, key: str, *, cls: str = "INTERNAL", doc_status: str = "active",
                 chunk_status: str = "active", quarantined: bool = False,
                 doc_type: str | None = None) -> str:
    from nexus.rid import chunk_rid, doc_rid

    uri = f"{tenant}:{key}"
    drid = doc_rid(uri)
    await con.execute(
        "INSERT INTO documents (rid,tenant,source_uri,hash,content_hash,title,status,doc_type) "
        "VALUES ($1,$2,$3,'h','h',$4,$5,$6)", drid, tenant, uri, key, doc_status, doc_type)
    crid = chunk_rid(drid, "root", 0)
    await con.execute(
        "INSERT INTO chunks (rid,tenant,source_uri,doc_rid,chunk_text,section_path,chunk_index,"
        "status,hash,classification,is_quarantined,tsvector_ko) "
        "VALUES ($1,$2,$3,$4,$5,'0. 절',0,$6,'h',$7::classification_level,$8,"
        "to_tsvector('simple','x'))",
        crid, tenant, uri, drid, "본문 " + key, chunk_status, cls, quarantined)
    return crid


@pytest.fixture
async def refs(db_pool):
    from nexus import db

    previous_pool = db._pool
    db._pool = db_pool
    async with db_pool.acquire() as con:
        for t in (_TENANT, _OTHER):
            await con.execute("DELETE FROM chunks WHERE tenant=$1", t)
            await con.execute("DELETE FROM documents WHERE tenant=$1", t)
        out = {
            "ok": await _chunk(con, _TENANT, "ok.md"),
            "quarantined": await _chunk(con, _TENANT, "q.md", quarantined=True),
            "inactive": await _chunk(con, _TENANT, "i.md", chunk_status="archived"),
            "doc_inactive": await _chunk(con, _TENANT, "di.md", doc_status="archived"),
            "restricted": await _chunk(con, _TENANT, "r.md", cls="RESTRICTED"),
            "other_scope": await _chunk(con, _OTHER, "o.md"),
            "journal": await _chunk(con, _TENANT, "j.md", doc_type="journal"),
        }
        yield out
        for t in (_TENANT, _OTHER):
            await con.execute("DELETE FROM chunks WHERE tenant=$1", t)
            await con.execute("DELETE FROM documents WHERE tenant=$1", t)
    db._pool = previous_pool


async def test_only_chunks_the_requester_can_read_now_come_back(refs):
    rows = await fill_for_chunks((_TENANT,), "INTERNAL", list(refs.values()),
                                 exclude_doc_types=("journal",))
    assert {r["rid"] for r in rows} == {refs["ok"]}


@pytest.mark.parametrize("case", ["quarantined", "inactive", "doc_inactive", "restricted",
                                  "other_scope", "journal"])
async def test_each_policy_case_drops_the_ref(refs, case):
    rows = await fill_for_chunks((_TENANT,), "INTERNAL", [refs[case]],
                                 exclude_doc_types=("journal",))
    assert rows == [], case


async def test_the_same_ref_comes_back_when_policy_allows_it(refs):
    """대조군 — 막은 것이 정책이지 조회가 깨진 것이 아니다."""
    rows = await fill_for_chunks((_TENANT, _OTHER), "RESTRICTED",
                                 [refs["restricted"], refs["other_scope"], refs["journal"]])
    assert {r["rid"] for r in rows} == {refs["restricted"], refs["other_scope"], refs["journal"]}
