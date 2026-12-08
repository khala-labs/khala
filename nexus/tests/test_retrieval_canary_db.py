"""검색 canary 의 DB 왕복 — SPEC-nexus-retrieval-canary §5 U1 (마이그레이션 055).

`db` 마커: 표를 비우지 않는다. 테스트마다 제 테넌트 이름을 쓰고 끝나면 지운다.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from nexus import canary

pytestmark = pytest.mark.db

_T0 = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _run(tenant, obs=None):
    return {
        "tenant": tenant, "clearance": "INTERNAL", "top_k": 10, "labels_revision": "2",
        "queries_sha": "q", "search_fingerprint": "fp", "embedding_model": "m",
        "embedding_column": "embedding_1024", "build_commit": None,
        "vector_index": {"indexes": [{"name": "i", "def": "d"}], "ivfflat_probes": "1"},
        "corpus_version_before": "cv", "corpus_version_after": "cv",
        "started_at": _T0, "finished_at": _T0,
        "observations": obs or [{"id": "a", "rids": ["c1"], "top_distance": canary.exact(0.5),
                                 "top_bm25": None, "degraded": []}],
    }


@pytest.fixture
async def con(db_pool):
    tenant = f"canary_test_{uuid.uuid4().hex[:8]}"
    async with db_pool.acquire() as c:
        yield c, tenant
        await c.execute("DELETE FROM retrieval_canary_baselines WHERE tenant = $1", tenant)
        await c.execute("DELETE FROM retrieval_canary_runs WHERE tenant = $1", tenant)


async def test_a_stored_run_reads_back_equal_including_edge_scores(con):
    c, tenant = con
    values = [0.1, 1 / 3, 5e-324, 1.7976931348623157e308, float("nan"), None, 0.30000000000000004]
    obs = [{"id": f"q{i}", "rids": ["c1", "c2"], "top_distance": canary.exact(v),
            "top_bm25": canary.exact(v), "degraded": []} for i, v in enumerate(values)]
    run = _run(tenant, obs)
    run_id = await canary.store_run(c, run, "no_baseline", {}, None)
    back = await canary.fetch_run(c, run_id)
    assert back["observations"] == obs
    assert back["vector_index"] == run["vector_index"]
    assert back["verdict"] == "no_baseline" and back["baseline_run_id"] is None
    # 되읽은 실행끼리의 비교는 같다(I2 가 저장 때문에 깨지지 않는다)
    assert canary.compare(back, {**run, "observations": back["observations"]})[0] == "same"


async def test_a_first_run_stays_without_baseline_until_accepted(con):
    c, tenant = con
    run_id = await canary.store_run(c, _run(tenant), "no_baseline", {}, None)
    assert await canary.fetch_baseline(c, tenant) is None
    await canary.accept(c, run_id, "owner", "first look")
    row, base = await canary.fetch_baseline(c, tenant)
    assert row["run_id"] == run_id and row["accepted_by"] == "owner" and row["note"] == "first look"
    assert base["id"] == run_id


@pytest.mark.parametrize("verdict", ["degraded", "unsettled"])
async def test_a_degraded_or_unsettled_run_cannot_be_accepted(con, verdict):
    c, tenant = con
    run_id = await canary.store_run(c, _run(tenant), verdict, {}, None)
    with pytest.raises(canary.CanaryRefused, match=verdict):
        await canary.accept(c, run_id, "owner")
    assert await canary.fetch_baseline(c, tenant) is None


async def test_accept_without_a_name_is_refused(con):
    c, tenant = con
    run_id = await canary.store_run(c, _run(tenant), "same", {}, None)
    with pytest.raises(canary.CanaryRefused, match="--by"):
        await canary.accept(c, run_id, "  ")


async def test_accepting_again_moves_the_baseline(con):
    c, tenant = con
    first = await canary.store_run(c, _run(tenant), "no_baseline", {}, None)
    second = await canary.store_run(c, _run(tenant), "explained_change", {"changed": 1}, first)
    await canary.accept(c, first, "owner")
    await canary.accept(c, second, "owner")
    row, _ = await canary.fetch_baseline(c, tenant)
    assert row["run_id"] == second
    assert (await canary.latest_run(c, tenant))["id"] == second


async def test_the_verdict_column_refuses_an_unknown_verdict(con):
    import asyncpg

    c, tenant = con
    with pytest.raises(asyncpg.CheckViolationError):
        await canary.store_run(c, _run(tenant), "fine", {}, None)


async def test_a_second_run_while_the_lock_is_held_stores_nothing(db_pool, con):
    """I9 — 잠금을 쥔 실행이 있으면 바로 `CanaryBusy`, 아무것도 저장하지 않는다."""
    c, tenant = con
    await c.fetchval("SELECT pg_advisory_lock(hashtext($1))", canary.LOCK_KEY)
    try:
        conf = canary.CanaryConfig(tenant=tenant, labels="unused.yaml")
        with pytest.raises(canary.CanaryBusy):
            await canary.run_canary(conf, {}, db_pool, deps=None)
    finally:
        await c.fetchval("SELECT pg_advisory_unlock(hashtext($1))", canary.LOCK_KEY)
    assert await canary.latest_run(c, tenant) is None


async def test_status_line_reads_the_latest_run_and_the_baseline(db_pool, con):
    c, tenant = con
    run_id = await canary.store_run(c, _run(tenant), "same", {}, None)
    await canary.accept(c, run_id, "owner")
    line = await canary.status_line({"canary": {"tenant": tenant, "labels": "x.yaml"}}, db_pool,
                                    now=_T0)
    assert line.startswith(f"canary {tenant}: same · 2026-12-09 12:00 UTC · baseline ")
    assert line.endswith(" by owner")
