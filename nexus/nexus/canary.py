"""검색 canary — 고정 라벨 질문을 라이브 인덱스에 묻고, 기록된 어떤 변화로도 설명되지 않는 결과 변화를
알린다 (SPEC-nexus-retrieval-canary).

⛔ **검색만 한다**(I1). `hybrid_search` 와 임베딩 서비스만 부르고, 답변 · 재작성 · 판정자 같은 LLM
호출은 하지 않는다. `search_log` 에도 쓰지 않는다(I8) — 쓰는 곳은 제 표 둘뿐이다.

⛔ **정확히 비교한다**(I2). 2026-12-08 측정에서 같은 질문 45개가 한 프로세스 3회 · 별도 프로세스 2회 ·
사이드카 재시작 뒤에 마지막 비트까지 같은 결과를 냈다(SPEC §2). 허용 오차는 측정이 그것을 요구할 때
더한다 — 먼저 넣으면 무엇을 덮는지 모른다.

⛔ **기준은 사람만 정한다**(I5). 실행은 스스로 기준이 되지 않는다 — 첫 실행도, 설명되는 변화도.

순서: 순수 함수(설정 · 해시 · 비교 · 상태 줄) → 실행 → 저장 · 기준.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

#: 판정 일곱 (§3.3). 이 순서가 곧 검사 순서다.
VERDICTS = ("degraded", "unsettled", "no_baseline", "baseline_mismatch", "same",
            "explained_change", "unexplained_change")

#: 결과가 바뀐 판정 — 상태 줄에 바뀐 질문 수가 붙는다.
CHANGE_VERDICTS = ("explained_change", "unexplained_change")

#: 종료 코드 (§3.6). 4·5 는 실행을 저장하지 않는다.
EXIT = {"same": 0, "explained_change": 0, "no_baseline": 0, "unexplained_change": 1,
        "degraded": 2, "unsettled": 2, "baseline_mismatch": 3}
EXIT_ERROR = 4
EXIT_BUSY = 5

#: 기준으로 받을 수 없는 판정 (I3).
NOT_ACCEPTABLE = ("degraded", "unsettled")

#: 설명 후보 셋 (§3.3 규칙 6). 하나라도 기준과 다르면 바뀐 결과는 설명된다.
EXPLAINERS = ("search_fingerprint", "corpus_version", "vector_index")

#: 기준과 같아야 비교가 성립하는 것 (§3.3 규칙 4).
COMPARABLE = ("tenant", "clearance", "top_k", "queries_sha")

#: 준비 확인에 쓰는 고정 문자열 (§3.2 단계 1).
WARMUP_TEXT = "canary readiness"

#: 실행 잠금의 키 (§3.2 단계 0). `hashtext()` 에 넣는다.
LOCK_KEY = "nexus.retrieval_canary"

_PACKAGE_ROOT = Path(__file__).resolve().parents[1]      # nexus/ — 라벨 경로의 기준


class CanaryNotConfigured(Exception):
    """`canary:` 블록에 필수 키가 없다. 메시지가 빠진 키를 말한다 (I6)."""


class CanaryBusy(Exception):
    """다른 실행이 잠금을 쥐고 있다 (I9)."""


class CanaryRefused(Exception):
    """기준으로 받을 수 없다 — 판정이 `degraded`·`unsettled` 이거나 실행이 없다."""


@dataclass(frozen=True)
class CanaryConfig:
    tenant: str
    labels: str
    clearance: str = "INTERNAL"
    top_k: int = 10
    ready_timeout_seconds: float = 300
    stale_after_days: float = 7
    on_reingest: bool = False

    @property
    def labels_path(self) -> Path:
        p = Path(self.labels)
        return p if p.is_absolute() else _PACKAGE_ROOT / p


def load_canary_config(config: dict | None) -> CanaryConfig:
    """`config.yaml` 의 `canary:` 블록. `tenant`·`labels` 는 기본값이 없다 (I6)."""
    block = (config or {}).get("canary") or {}
    if not isinstance(block, dict):
        raise CanaryNotConfigured("canary: must be a mapping")
    missing = [k for k in ("tenant", "labels") if not str(block.get(k) or "").strip()]
    if missing:
        raise CanaryNotConfigured("canary." + ", canary.".join(missing) + " is not set (no default)")
    return CanaryConfig(
        tenant=str(block["tenant"]).strip(),
        labels=str(block["labels"]).strip(),
        clearance=str(block.get("clearance") or "INTERNAL"),
        top_k=int(block.get("top_k") or 10),
        ready_timeout_seconds=float(block.get("ready_timeout_seconds", 300)),
        stale_after_days=float(block.get("stale_after_days", 7)),
        on_reingest=bool(block.get("on_reingest", False)),
    )


def queries_sha(queries: Sequence[dict]) -> str:
    """질문 셋의 지문 — 파일 순서대로 각 질문의 `id` 와 `query` (§3.2 단계 4).

    질문을 복사해 두지 않고(I7) 이 값으로 기준과 같은 질문인지 가른다. 순서가 바뀌어도 값이 바뀐다.
    """
    h = hashlib.sha256()
    for q in queries:
        h.update(str(q["id"]).encode("utf-8"))
        h.update(b"\x1f")
        h.update(str(q["query"]).encode("utf-8"))
        h.update(b"\x1e")
    return h.hexdigest()


def exact(value: float | None) -> str | None:
    """점수를 비트 그대로 남긴다 (§3.2 단계 5). JSON 수로 두면 되읽을 때 같은 float 라는 보장이 없다."""
    return None if value is None else float(value).hex()


def change_kind(base: dict, run: dict) -> str | None:
    """한 질문이 어떻게 바뀌었나 — `top1` · `set` · `order` · `scores`, 같으면 None (§3.3)."""
    b, r = list(base.get("rids") or []), list(run.get("rids") or [])
    if b[:1] != r[:1]:
        return "top1"
    if set(b) != set(r):
        return "set"
    if b != r:
        return "order"
    if (base.get("top_distance"), base.get("top_bm25")) != (run.get("top_distance"),
                                                             run.get("top_bm25")):
        return "scores"
    return None


def _corpus(run: dict) -> str:
    return run.get("corpus_version_after") or ""


def compare(baseline: dict | None, run: dict) -> tuple[str, dict]:
    """`(판정, 상세)`. 순수. §3.3 의 순서대로 하나만 돌려준다."""
    degraded = [{"id": o["id"], "legs": list(o["degraded"])}
                for o in run["observations"] if o.get("degraded")]
    if degraded:
        return "degraded", {"questions": degraded}
    before, after = run.get("corpus_version_before") or "", run.get("corpus_version_after") or ""
    if not before or not after or before != after:
        # 빈 버전은 아무것도 설명하지 않는다(I4) — 못 센 코퍼스 위의 비교는 성립하지 않는다.
        return "unsettled", {"corpus_version_before": before, "corpus_version_after": after}
    if baseline is None:
        return "no_baseline", {}
    mismatch = [k for k in COMPARABLE if baseline.get(k) != run.get(k)]
    if mismatch:
        return "baseline_mismatch", {"fields": mismatch}
    base_obs = {o["id"]: o for o in baseline["observations"]}
    changed = []
    for o in run["observations"]:
        kind = change_kind(base_obs.get(o["id"], {}), o)
        if kind is not None:
            changed.append({"id": o["id"], "kind": kind})
    if not changed:
        return "same", {}
    explained_by = [k for k in EXPLAINERS
                    if (_corpus(baseline) != _corpus(run) if k == "corpus_version"
                        else baseline.get(k) != run.get(k))]
    detail = {"changed": len(changed), "questions": changed}
    if explained_by:
        return "explained_change", {**detail, "explained_by": explained_by}
    return "unexplained_change", detail


def exit_code(verdict: str) -> int:
    return EXIT[verdict]


def _when(value: datetime | None) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if value else "?"


def verdict_line(tenant: str, run: dict | None, baseline: dict | None, *,
                 now: datetime, stale_after_days: float) -> str:
    """`nexus status` 의 한 줄 (§3.6)."""
    if run is None:
        return f"canary {tenant}: never run"
    verdict = run["verdict"]
    count = ""
    if verdict in CHANGE_VERDICTS:
        count = f" ({(run.get('verdict_detail') or {}).get('changed', '?')} changed)"
    base = (f"baseline {_when(baseline.get('accepted_at'))} by {baseline.get('accepted_by')}"
            if baseline else "baseline none")
    line = f"canary {tenant}: {verdict}{count} · {_when(run.get('finished_at'))} · {base}"
    finished = run.get("finished_at")
    if finished is not None and now - finished > timedelta(days=stale_after_days):
        line += " · stale"
    return line


# ── 실행 ────────────────────────────────────────────────────────────────────

async def wait_ready(svc, timeout: float, *, interval: float = 10.0,
                     sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
                     clock: Callable[[], float] = time.monotonic) -> bool:
    """임베딩 백엔드가 실제로 답할 때까지 기다린다 (§3.2 단계 1).

    health 200 은 준비가 아니다 — 2026-12-08 에 사이드카가 모델을 적재하는 동안 health 는 200 이었고
    검색은 45건 모두 벡터 경로 없이 돌았다. 검색과 **같은 인스턴스**로 한 번 임베딩해 본다.
    시간이 지나도 실행은 계속한다 — 그때 죽은 경로는 판정 `degraded` 가 말한다.
    """
    start = clock()
    while True:
        try:
            await svc.embed_query(WARMUP_TEXT)
            return True
        except Exception:  # noqa: BLE001 — 준비 안 됨과 장애를 여기서 가르지 않는다
            if clock() - start >= timeout:
                return False
            await sleep(interval)


async def vector_index(con, column: str) -> dict:
    """설정 컬럼의 벡터 인덱스 정의와 세션의 `ivfflat.probes` (§3.2 단계 4).

    `search_fingerprint` 는 둘 다 안 본다. 인덱스는 근사라서 재구성이 결과를 바꿀 수 있다(§2).
    """
    rows = await con.fetch(
        "SELECT indexname, indexdef FROM pg_indexes "
        "WHERE tablename = 'chunks' AND indexdef ~ ('USING (ivfflat|hnsw) \\(' || $1 || ' ')"
        " ORDER BY indexname", column)
    try:
        probes = await con.fetchval("SHOW ivfflat.probes")
    except Exception:  # noqa: BLE001 — 확장이 없으면 그 사실이 값이다
        probes = None
    return {"indexes": [{"name": r["indexname"], "def": r["indexdef"]} for r in rows],
            "ivfflat_probes": probes}


def read_labels(conf: CanaryConfig) -> tuple[dict, list[dict]]:
    import yaml

    labels = yaml.safe_load(conf.labels_path.read_text(encoding="utf-8"))
    queries = labels.get("queries") if isinstance(labels, dict) else None
    if not isinstance(queries, list) or not queries:
        raise ValueError(f"{conf.labels}: no `queries` list")
    for q in queries:
        if not isinstance(q, dict) or "id" not in q or "query" not in q:
            raise ValueError(f"{conf.labels}: every question needs `id` and `query`")
    return labels, queries


def resolve_canary_tenant(labels: dict, conf: CanaryConfig) -> str:
    """설정의 테넌트를 명시 테넌트로 `resolve_tenant` 에 넘긴다(§3.1). 규칙을 여기 다시 쓰지 않는다."""
    from nexus.eval_corpus import resolve_tenant

    tenant, _ = resolve_tenant(labels, conf.tenant)
    return tenant


@dataclass
class Deps:
    """실행이 바깥에서 받는 것. 테스트가 갈아 끼운다."""
    search: Callable[..., Awaitable[Any]]
    embedding_svc: Any
    corpus_version: Callable[[str, str, Any], Awaitable[str]]
    search_fingerprint: Callable[[dict], str]
    embedding_column: str


def default_deps(config: dict) -> Deps:
    from nexus.index.vector_index import configured_column
    from nexus.providers.embedding import embedding_service_from_config
    from nexus.search.hybrid import hybrid_search
    from nexus.search.versions import corpus_version, search_fingerprint

    return Deps(search=hybrid_search, embedding_svc=embedding_service_from_config(config),
                corpus_version=corpus_version, search_fingerprint=search_fingerprint,
                embedding_column=configured_column(config))


async def collect_run(conf: CanaryConfig, config: dict, pool, deps: Deps, *,
                      environ: dict | None = None,
                      now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                      ready: Callable[..., Awaitable[bool]] = wait_ready) -> dict:
    """한 실행의 관측을 모은다 (§3.2 단계 1~5). 잠금은 부르는 쪽이 쥔다. 아무것도 쓰지 않는다."""
    env = os.environ if environ is None else environ
    labels, queries = read_labels(conf)
    tenant = resolve_canary_tenant(labels, conf)
    started = now()
    await ready(deps.embedding_svc, conf.ready_timeout_seconds)
    async with pool.acquire() as con:
        index = await vector_index(con, deps.embedding_column)
    before = await deps.corpus_version(tenant, conf.clearance, pool)
    observations = []
    for q in queries:
        r = await deps.search(q["query"], tenant=tenant, clearance=conf.clearance, top_k=conf.top_k,
                              embedding_svc=deps.embedding_svc, config=config)
        c = getattr(r, "confidence", None)
        observations.append({
            "id": str(q["id"]),
            "rids": [h.rid for h in r.hits],
            "top_distance": exact(getattr(c, "top_distance", None)),
            "top_bm25": exact(getattr(c, "top_bm25", None)),
            "degraded": list(r.degraded or []),
        })
    after = await deps.corpus_version(tenant, conf.clearance, pool)
    return {
        "tenant": tenant, "clearance": conf.clearance, "top_k": conf.top_k,
        "labels_revision": str(labels.get("revision", "")), "queries_sha": queries_sha(queries),
        "search_fingerprint": deps.search_fingerprint(config),
        "embedding_model": getattr(deps.embedding_svc, "model", None),
        "embedding_column": deps.embedding_column,
        "build_commit": (env.get("NEXUS_BUILD_COMMIT") or "").strip() or None,
        "vector_index": index,
        "corpus_version_before": before, "corpus_version_after": after,
        "started_at": started, "finished_at": now(),
        "observations": observations,
    }


# ── 저장 · 기준 ─────────────────────────────────────────────────────────────

_RUN_COLUMNS = ("tenant", "clearance", "top_k", "labels_revision", "queries_sha", "search_fingerprint",
                "embedding_model", "embedding_column", "build_commit", "vector_index",
                "corpus_version_before", "corpus_version_after", "started_at", "finished_at",
                "verdict", "verdict_detail", "baseline_run_id", "observations")
_JSON = ("vector_index", "verdict_detail", "observations")


def _row_to_run(row) -> dict:
    out = dict(row)
    for k in _JSON:
        if isinstance(out.get(k), str):
            out[k] = json.loads(out[k])
    return out


async def store_run(con, run: dict, verdict: str, detail: dict, baseline_run_id: int | None) -> int:
    values = {**run, "verdict": verdict, "verdict_detail": detail, "baseline_run_id": baseline_run_id}
    args = [json.dumps(values[k], ensure_ascii=False) if k in _JSON else values[k]
            for k in _RUN_COLUMNS]
    placeholders = ", ".join(f"${i}::jsonb" if k in _JSON else f"${i}"
                             for i, k in enumerate(_RUN_COLUMNS, 1))
    return await con.fetchval(
        f"INSERT INTO retrieval_canary_runs ({', '.join(_RUN_COLUMNS)}) "   # noqa: S608 — 고정 이름
        f"VALUES ({placeholders}) RETURNING id", *args)


async def fetch_run(con, run_id: int) -> dict | None:
    row = await con.fetchrow("SELECT * FROM retrieval_canary_runs WHERE id = $1", run_id)
    return _row_to_run(row) if row else None


async def latest_run(con, tenant: str) -> dict | None:
    row = await con.fetchrow(
        "SELECT * FROM retrieval_canary_runs WHERE tenant = $1 ORDER BY id DESC LIMIT 1", tenant)
    return _row_to_run(row) if row else None


async def fetch_baseline(con, tenant: str) -> tuple[dict, dict] | None:
    """`(기준 행, 기준이 가리키는 실행)` 또는 None."""
    b = await con.fetchrow("SELECT * FROM retrieval_canary_baselines WHERE tenant = $1", tenant)
    if b is None:
        return None
    run = await fetch_run(con, b["run_id"])
    return (dict(b), run) if run else None


async def accept(con, run_id: int, by: str, note: str | None = None) -> dict:
    """실행 하나를 그 테넌트의 기준으로 삼는다 (§3.4). `degraded`·`unsettled` 는 거부한다(I3)."""
    if not (by or "").strip():
        raise CanaryRefused("--by is required")
    run = await fetch_run(con, run_id)
    if run is None:
        raise CanaryRefused(f"no run {run_id}")
    if run["verdict"] in NOT_ACCEPTABLE:
        raise CanaryRefused(f"run {run_id} is {run['verdict']} — it cannot be a baseline")
    await con.execute(
        "INSERT INTO retrieval_canary_baselines (tenant, run_id, accepted_by, accepted_at, note) "
        "VALUES ($1, $2, $3, now(), $4) "
        "ON CONFLICT (tenant) DO UPDATE SET run_id = EXCLUDED.run_id, "
        "accepted_by = EXCLUDED.accepted_by, accepted_at = EXCLUDED.accepted_at, note = EXCLUDED.note",
        run["tenant"], run_id, by.strip(), note)
    return run


async def run_canary(conf: CanaryConfig, config: dict, pool, deps: Deps, **kw) -> tuple[int, str, dict]:
    """잠금 → 관측 → 비교 → 저장. `(실행 id, 판정, 상세)`. 잠금이 쥐여 있으면 `CanaryBusy`."""
    async with pool.acquire() as lock:
        if not await lock.fetchval("SELECT pg_try_advisory_lock(hashtext($1))", LOCK_KEY):
            raise CanaryBusy("another canary run holds the lock")
        try:
            run = await collect_run(conf, config, pool, deps, **kw)
            found = await fetch_baseline(lock, run["tenant"])
            baseline = found[1] if found else None
            verdict, detail = compare(baseline, run)
            run_id = await store_run(lock, run, verdict, detail,
                                     baseline["id"] if baseline else None)
            return run_id, verdict, detail
        finally:
            await lock.execute("SELECT pg_advisory_unlock(hashtext($1))", LOCK_KEY)


async def status_line(config: dict, pool, *, now: datetime | None = None) -> str:
    """`nexus status` 가 찍는 한 줄. 설정이 없으면 `canary: not configured`."""
    try:
        conf = load_canary_config(config)
    except CanaryNotConfigured:
        return "canary: not configured"
    async with pool.acquire() as con:
        run = await latest_run(con, conf.tenant)
        found = await fetch_baseline(con, conf.tenant)
    return verdict_line(conf.tenant, run, found[0] if found else None,
                        now=now or datetime.now(timezone.utc),
                        stale_after_days=conf.stale_after_days)
