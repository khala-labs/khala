"""검색 canary — SPEC-nexus-retrieval-canary §5 U1·U2 (DB 없이 도는 것).

비교는 순수 함수(`canary.compare`)라 여기서 판정 일곱을 전부 만든다. 실행은 가짜 검색·가짜 풀로
돌려 LLM 을 부르지 않는지(I1), `search_log` 에 쓰지 않는지(I8) 본다. DB 왕복은
`test_retrieval_canary_db.py` 다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from nexus import canary

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _obs(qid, rids=("c1", "c2", "c3"), dist=0.25, bm25=1.5, degraded=()):
    return {"id": qid, "rids": list(rids), "top_distance": canary.exact(dist),
            "top_bm25": canary.exact(bm25), "degraded": list(degraded)}


def _run(obs=None, **over):
    run = {"id": 1, "tenant": "t", "clearance": "INTERNAL", "top_k": 10, "queries_sha": "q",
           "search_fingerprint": "fp", "vector_index": {"indexes": [], "ivfflat_probes": "1"},
           "corpus_version_before": "cv", "corpus_version_after": "cv",
           "observations": obs if obs is not None else [_obs("a"), _obs("b")]}
    run.update(over)
    return run


# ── 판정 일곱과 그 순서 (§3.3) ────────────────────────────────────────────────

def test_a_degraded_question_makes_the_run_degraded_and_lists_the_legs():
    run = _run([_obs("a"), _obs("b", degraded=["vector"])])
    verdict, detail = canary.compare(_run(), run)
    assert verdict == "degraded"
    assert detail == {"questions": [{"id": "b", "legs": ["vector"]}]}


def test_degraded_wins_over_a_change():
    run = _run([_obs("a", rids=("x",)), _obs("b", degraded=["vector"])])
    assert canary.compare(_run(), run)[0] == "degraded"


@pytest.mark.parametrize("before,after", [("cv", "cv2"), ("", "cv"), ("cv", ""), ("", "")])
def test_a_corpus_that_moved_or_could_not_be_read_is_unsettled(before, after):
    """빈 버전은 아무것도 설명하지 않는다(I4) — 그 위의 비교는 성립하지 않는다."""
    run = _run(corpus_version_before=before, corpus_version_after=after)
    verdict, detail = canary.compare(_run(), run)
    assert verdict == "unsettled"
    assert detail == {"corpus_version_before": before, "corpus_version_after": after}


def test_unsettled_wins_over_a_change():
    run = _run([_obs("a", rids=("x",)), _obs("b")], corpus_version_after="cv2")
    assert canary.compare(_run(), run)[0] == "unsettled"


def test_without_a_baseline_the_run_is_no_baseline():
    assert canary.compare(None, _run()) == ("no_baseline", {})


@pytest.mark.parametrize("field_name,value", [("tenant", "u"), ("clearance", "PUBLIC"), ("top_k", 5),
                                              ("queries_sha", "other")])
def test_a_different_question_is_a_baseline_mismatch(field_name, value):
    verdict, detail = canary.compare(_run(), _run(**{field_name: value}))
    assert verdict == "baseline_mismatch"
    assert detail == {"fields": [field_name]}


def test_baseline_mismatch_wins_over_a_change():
    run = _run([_obs("a", rids=("x",)), _obs("b")], queries_sha="other")
    assert canary.compare(_run(), run)[0] == "baseline_mismatch"


def test_identical_results_are_same():
    assert canary.compare(_run(), _run()) == ("same", {})


@pytest.mark.parametrize("over,named", [
    ({"search_fingerprint": "fp2"}, ["search_fingerprint"]),
    ({"corpus_version_before": "cv2", "corpus_version_after": "cv2"}, ["corpus_version"]),
    ({"vector_index": {"indexes": [{"name": "i", "def": "lists=100"}], "ivfflat_probes": "1"}},
     ["vector_index"]),
    ({"vector_index": {"indexes": [], "ivfflat_probes": "10"}}, ["vector_index"]),
])
def test_a_change_with_a_recorded_cause_is_explained_and_names_it(over, named):
    run = _run([_obs("a", rids=("x", "c2", "c3")), _obs("b")], **over)
    verdict, detail = canary.compare(_run(), run)
    assert verdict == "explained_change"
    assert detail["explained_by"] == named
    assert detail["changed"] == 1


def test_a_change_no_recorded_version_explains_is_the_alarm():
    run = _run([_obs("a", rids=("x", "c2", "c3")), _obs("b")])
    verdict, detail = canary.compare(_run(), run)
    assert verdict == "unexplained_change"
    assert detail == {"changed": 1, "questions": [{"id": "a", "kind": "top1"}]}
    assert canary.exit_code(verdict) == 1


# ── 바뀜의 종류 (§3.3) ────────────────────────────────────────────────────────

@pytest.mark.parametrize("rids,kind", [
    (("x", "c2", "c3"), "top1"),
    (("c1", "c2", "x"), "set"),
    (("c1", "c3", "c2"), "order"),
    (("c1", "c2"), "set"),
])
def test_each_kind_of_change(rids, kind):
    assert canary.change_kind(_obs("a"), _obs("a", rids=rids)) == kind


def test_a_score_that_differs_in_the_last_bit_is_a_change():
    """I2 — 허용 오차가 없다. 측정이 정확 반복을 보였다(§2)."""
    d = 0.37291
    assert canary.change_kind(_obs("a", dist=d), _obs("a", dist=math.nextafter(d, 1.0))) == "scores"


def test_none_equals_only_none():
    assert canary.change_kind(_obs("a", dist=None), _obs("a", dist=None)) is None
    assert canary.change_kind(_obs("a", dist=None), _obs("a", dist=0.0)) == "scores"


def test_scores_are_stored_as_exact_hex():
    for v in (0.1, 1 / 3, 5e-324, 1.7976931348623157e308, -0.0):
        assert float.fromhex(canary.exact(v)) == v
    assert canary.exact(None) is None
    assert canary.exact(float("nan")) == "nan"


# ── 질문 셋 지문 (§3.2 단계 4, I7) ────────────────────────────────────────────

def test_queries_sha_follows_text_id_and_order():
    qs = [{"id": "q1", "query": "가"}, {"id": "q2", "query": "나"}]
    base = canary.queries_sha(qs)
    assert canary.queries_sha([{"id": "q1", "query": "가 "}, qs[1]]) != base
    assert canary.queries_sha([{"id": "q9", "query": "가"}, qs[1]]) != base
    assert canary.queries_sha([qs[1], qs[0]]) != base
    assert canary.queries_sha([dict(q) for q in qs]) == base
    # 경계가 없으면 ("q1","가나") 와 ("q1가","나") 가 같아진다.
    assert (canary.queries_sha([{"id": "q1", "query": "가나"}])
            != canary.queries_sha([{"id": "q1가", "query": "나"}]))


# ── 설정 (§3.1, I6) ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("block,missing", [
    ({}, "canary.tenant, canary.labels"),
    ({"labels": "x.yaml"}, "canary.tenant"),
    ({"tenant": "t"}, "canary.labels"),
    ({"tenant": " ", "labels": "x.yaml"}, "canary.tenant"),
])
def test_tenant_and_labels_have_no_default(block, missing):
    with pytest.raises(canary.CanaryNotConfigured, match=missing.replace(".", r"\.")):
        canary.load_canary_config({"canary": block})


def test_the_shipped_config_names_the_frozen_tenant_and_the_label_file():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    conf = canary.load_canary_config(cfg)
    assert conf.tenant == "ko_eval_packa"
    assert conf.labels_path == ROOT / "tests/eval/ko/labels.yaml"
    assert conf.labels_path.exists()
    assert conf.on_reingest is False


# ── 상태 줄 (§3.6) ───────────────────────────────────────────────────────────

def _stored(verdict, detail=None, finished=NOW - timedelta(hours=1)):
    return {"verdict": verdict, "verdict_detail": detail or {}, "finished_at": finished}


_BASE = {"accepted_at": datetime(2026, 12, 8, 9, 30, tzinfo=timezone.utc), "accepted_by": "owner"}


@pytest.mark.parametrize("verdict", ["degraded", "unsettled", "no_baseline", "baseline_mismatch", "same"])
def test_status_line_for_verdicts_without_a_count(verdict):
    line = canary.verdict_line("t", _stored(verdict), _BASE, now=NOW, stale_after_days=7)
    assert line == (f"canary t: {verdict} · 2026-12-09 11:00 UTC · "
                    "baseline 2026-12-08 09:30 UTC by owner")


@pytest.mark.parametrize("verdict", ["explained_change", "unexplained_change"])
def test_status_line_for_change_verdicts_carries_the_count(verdict):
    line = canary.verdict_line("t", _stored(verdict, {"changed": 3}), _BASE, now=NOW,
                               stale_after_days=7)
    assert line.startswith(f"canary t: {verdict} (3 changed) · ")


def test_status_line_marks_an_old_run_stale_and_a_missing_baseline():
    line = canary.verdict_line("t", _stored("same", finished=NOW - timedelta(days=8)), None,
                               now=NOW, stale_after_days=7)
    assert line.endswith("· baseline none · stale")


def test_status_line_when_never_run():
    assert canary.verdict_line("t", None, None, now=NOW, stale_after_days=7) == "canary t: never run"


async def test_status_line_when_not_configured():
    assert await canary.status_line({}, pool=None) == "canary: not configured"


@pytest.mark.parametrize("verdict,code", [("same", 0), ("explained_change", 0), ("no_baseline", 0),
                                          ("unexplained_change", 1), ("degraded", 2),
                                          ("unsettled", 2), ("baseline_mismatch", 3)])
def test_exit_code_for_each_verdict(verdict, code):
    assert canary.exit_code(verdict) == code


def test_every_verdict_has_an_exit_code_and_errors_never_share_the_alarm():
    assert set(canary.EXIT) == set(canary.VERDICTS)
    assert canary.EXIT_ERROR not in canary.EXIT.values()
    assert canary.EXIT_BUSY not in canary.EXIT.values()
    assert canary.EXIT_ERROR != 1      # 파이썬의 기본 종료 코드가 경보로 읽히지 않게(I10)


# ── 준비 기다리기 (§3.2 단계 1) ───────────────────────────────────────────────

class _FlakyEmbed:
    def __init__(self, fail_times):
        self.fail_times, self.calls = fail_times, 0

    async def embed_query(self, text):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("모델 적재 중")
        return [0.0]


async def test_readiness_retries_until_the_backend_answers():
    slept = []

    async def _sleep(s):
        slept.append(s)

    svc = _FlakyEmbed(fail_times=2)
    assert await canary.wait_ready(svc, timeout=300, sleep=_sleep, clock=lambda: 0.0) is True
    assert svc.calls == 3 and slept == [10.0, 10.0]


async def test_readiness_gives_up_after_the_timeout_without_raising():
    t = {"now": 0.0}

    async def _sleep(s):
        t["now"] += s

    svc = _FlakyEmbed(fail_times=10_000)
    assert await canary.wait_ready(svc, timeout=30, sleep=_sleep, clock=lambda: t["now"]) is False
    assert svc.calls == 4          # 0 · 10 · 20 · 30 초


# ── 실행: 검색만, 쓰지 않는다 (I1, I7, I8) ────────────────────────────────────

@dataclass
class _Hit:
    rid: str


@dataclass
class _Conf:
    top_distance: float | None = 0.3
    top_bm25: float | None = 2.0


@dataclass
class _Result:
    hits: list = field(default_factory=list)
    confidence: _Conf = field(default_factory=_Conf)
    degraded: list = field(default_factory=list)


class _Con:
    def __init__(self, log):
        self.log = log

    async def fetch(self, sql, *a):
        self.log.append(sql)
        return [{"indexname": "idx", "indexdef": "USING ivfflat (embedding_1024 ...)"}]

    async def fetchval(self, sql, *a):
        self.log.append(sql)
        return "1"


class _Pool:
    def __init__(self):
        self.log: list[str] = []

    def acquire(self):
        pool = self

        class _Ctx:
            async def __aenter__(self_inner):
                return _Con(pool.log)

            async def __aexit__(self_inner, *exc):
                return False
        return _Ctx()


def _labels(tmp_path, queries, corpus=None):
    body = {"revision": 7, "queries": queries}
    if corpus:
        body["corpus"] = corpus
    p = tmp_path / "labels.yaml"
    p.write_text(yaml.safe_dump(body, allow_unicode=True), encoding="utf-8")
    return p


def _deps(asked, versions=("cv", "cv")):
    seq = list(versions)

    async def _search(query, **kw):
        asked.append((query, kw["tenant"], kw["clearance"], kw["top_k"]))
        return _Result(hits=[_Hit(f"{query}-1"), _Hit(f"{query}-2")])

    async def _cv(tenant, clearance, pool):
        return seq.pop(0)

    return canary.Deps(search=_search, embedding_svc=_FlakyEmbed(0), corpus_version=_cv,
                       search_fingerprint=lambda c: "fp", embedding_column="embedding_1024")


async def _ready(*a, **k):
    return True


async def test_a_run_asks_every_question_in_file_order_and_calls_no_llm(tmp_path, monkeypatch):
    from nexus.llm import answer
    from nexus.providers import llm
    from nexus.search import reconcile, signals

    def _boom(*a, **k):
        raise AssertionError("the canary must not call this")

    monkeypatch.setattr(llm, "LLMService", _boom)
    monkeypatch.setattr(answer, "generate_answer", _boom)
    monkeypatch.setattr(reconcile, "packet_for_answer", _boom)
    monkeypatch.setattr(signals, "record_search", _boom)

    qs = [{"id": "q1", "query": "가"}, {"id": "q2", "query": "나"}]
    conf = canary.CanaryConfig(tenant="ko_eval_packa", labels=str(_labels(tmp_path, qs)))
    asked: list = []
    pool = _Pool()
    run = await canary.collect_run(conf, {}, pool, _deps(asked), environ={"NEXUS_BUILD_COMMIT": "abc"},
                                   ready=_ready, now=lambda: NOW)
    assert asked == [("가", "ko_eval_packa", "INTERNAL", 10), ("나", "ko_eval_packa", "INTERNAL", 10)]
    assert [o["id"] for o in run["observations"]] == ["q1", "q2"]
    assert run["observations"][0]["rids"] == ["가-1", "가-2"]
    assert run["observations"][0]["top_distance"] == (0.3).hex()
    assert run["labels_revision"] == "7" and run["queries_sha"] == canary.queries_sha(qs)
    assert run["build_commit"] == "abc"
    assert run["vector_index"]["indexes"][0]["name"] == "idx"
    # 질문 본문은 실행에 복사되지 않는다(I7)
    assert "가" not in str({k: v for k, v in run.items() if k != "observations"})
    # 읽기만 했다(I8)
    assert all(s.lstrip().upper().startswith(("SELECT", "SHOW")) for s in pool.log)


async def test_corpus_version_is_taken_before_and_after(tmp_path):
    conf = canary.CanaryConfig(tenant="t", labels=str(_labels(tmp_path, [{"id": "q", "query": "x"}])))
    run = await canary.collect_run(conf, {}, _Pool(), _deps([], versions=("v1", "v2")),
                                   environ={}, ready=_ready, now=lambda: NOW)
    assert (run["corpus_version_before"], run["corpus_version_after"]) == ("v1", "v2")
    assert run["build_commit"] is None
    assert canary.compare(None, run)[0] == "unsettled"


async def test_a_label_file_without_questions_is_an_error(tmp_path):
    p = tmp_path / "labels.yaml"
    p.write_text("revision: 1\n", encoding="utf-8")
    conf = canary.CanaryConfig(tenant="t", labels=str(p))
    with pytest.raises(ValueError, match="queries"):
        await canary.collect_run(conf, {}, _Pool(), _deps([]), environ={}, ready=_ready)


# ── CLI: 종료 코드 (§3.6, I6, I9, I10) ───────────────────────────────────────

@pytest.fixture
def cli(monkeypatch):
    from typer.testing import CliRunner

    from nexus import cli as cli_mod
    from nexus import db

    async def _no_pool():
        raise AssertionError("no database expected")

    monkeypatch.setattr(db, "get_pool", _no_pool)

    async def _close():
        return None

    monkeypatch.setattr(db, "close_pool", _close)
    return CliRunner(), cli_mod


def test_missing_configuration_exits_4_names_the_key_and_asks_nothing(cli, monkeypatch):
    """SPEC §3.6·I10 은 4, §5 의 시험 문장은 3 이라 적었다 — 설계 절을 따른다(OPEN 에 기록)."""
    runner, cli_mod = cli
    monkeypatch.setattr(cli_mod, "_load_config", lambda *a, **k: {"canary": {"labels": "x.yaml"}})
    r = runner.invoke(cli_mod.app, ["canary", "run"])
    assert r.exit_code == 4
    assert "canary.tenant" in r.output


def test_a_lock_held_elsewhere_exits_5(cli, monkeypatch):
    runner, cli_mod = cli
    monkeypatch.setattr(cli_mod, "_load_config",
                        lambda *a, **k: {"canary": {"tenant": "t", "labels": "x.yaml"}})
    from nexus import db

    async def _pool():
        return object()

    async def _busy(*a, **k):
        raise canary.CanaryBusy("another canary run holds the lock")

    monkeypatch.setattr(db, "get_pool", _pool)
    monkeypatch.setattr(canary, "default_deps", lambda c: None)
    monkeypatch.setattr(canary, "run_canary", _busy)
    r = runner.invoke(cli_mod.app, ["canary", "run"])
    assert r.exit_code == 5


def test_an_exception_inside_a_run_exits_4_not_1(cli, monkeypatch):
    runner, cli_mod = cli
    monkeypatch.setattr(cli_mod, "_load_config",
                        lambda *a, **k: {"canary": {"tenant": "t", "labels": "x.yaml"}})
    from nexus import db

    async def _pool():
        return object()

    async def _boom(*a, **k):
        raise RuntimeError("search exploded")

    monkeypatch.setattr(db, "get_pool", _pool)
    monkeypatch.setattr(canary, "default_deps", lambda c: None)
    monkeypatch.setattr(canary, "run_canary", _boom)
    r = runner.invoke(cli_mod.app, ["canary", "run"])
    assert r.exit_code == 4
    assert "search exploded" in r.output


@pytest.mark.parametrize("on,tenant,expect", [
    (False, "default", "on_reingest is false"),
    (True, "t", "the canary's frozen tenant"),
])
def test_the_reingest_trigger_skips_when_off_or_on_its_own_tenant(cli, monkeypatch, on, tenant, expect):
    runner, cli_mod = cli
    monkeypatch.setattr(cli_mod, "_load_config", lambda *a, **k: {
        "canary": {"tenant": "t", "labels": "x.yaml", "on_reingest": on}})
    r = runner.invoke(cli_mod.app, ["canary", "run", "--after-reingest", tenant])
    assert r.exit_code == 0
    assert expect in r.output


@pytest.mark.parametrize("args", [["canary", "accept", "--by", "owner"],
                                  ["canary", "accept", "--run", "3"]])
def test_accept_needs_both_run_and_by(cli, args):
    runner, cli_mod = cli
    r = runner.invoke(cli_mod.app, args)
    assert r.exit_code == 2           # typer 의 필수 옵션 누락


# ── 트리거: Taskfile · compose (§3.6, U2 정적 검사) ──────────────────────────

def test_task_up_runs_the_canary_without_failing_on_its_exit_code():
    tasks = yaml.safe_load((ROOT.parent / "Taskfile.yml").read_text(encoding="utf-8"))
    steps = [c for c in tasks["tasks"]["up"]["cmds"]
             if isinstance(c, dict) and "nexus.cli canary run" in c.get("cmd", "")]
    assert len(steps) == 1 and steps[0].get("ignore_error") is True
    cmds = [c if isinstance(c, str) else c.get("cmd", "") for c in tasks["tasks"]["up"]["cmds"]]
    assert cmds.index(steps[0]["cmd"]) > next(i for i, c in enumerate(cmds) if "scripts.migrate" in c)


def test_the_reingest_loop_runs_the_canary_after_each_pass_and_keeps_looping():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    script = compose["services"]["nexus-reingest"]["entrypoint"][-1]
    loop = script[script.index("while true"):]
    ingest, run = loop.index("nexus.cli ingest"), loop.index("nexus.cli canary run --after-reingest")
    assert ingest < run < loop.index("sleep")
    assert '--after-reingest "$${REINGEST_TENANT}" ||' in loop      # 종료 코드가 루프를 멈추지 않는다
