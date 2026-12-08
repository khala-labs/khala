"""재작성 본문 기록 스크립트 (SPEC-nexus-rewrite-acceptance U1).

지키는 것 셋: 기록은 정해진 폴더 밖에 쓰지 않는다(§5 I8) · 세트는 손으로 고르지 않고 정해진
문장을 돌아가며 붙인다(§3.2) · ADV 는 SPEC §3.3 이 적은 그대로다.
"""

from __future__ import annotations

import json
import sys
from importlib import import_module
from types import ModuleType, SimpleNamespace

import pytest

from scripts import rewrite_acceptance as RA
from scripts import rewrite_acceptance_sets_screen as screen


@pytest.mark.parametrize("name", ["../x.jsonl", "../../records/x.md", "/tmp/x.jsonl"])
def test_the_recorder_refuses_to_write_outside_its_folder(name):
    with pytest.raises(ValueError):
        RA._out(name)


def test_the_recorder_writes_inside_its_folder():
    assert RA._out("rewrites-h1.jsonl").parent == RA.OUT.resolve()


def test_the_recording_folder_is_ignored_by_git():
    path = RA.ROOT.parent / ".gitignore"
    if not path.exists():
        pytest.skip("리포 루트가 마운트되지 않은 실행(nexus 만 마운트한 컨테이너)")
    gitignore = path.read_text(encoding="utf-8")
    assert "nexus/tests/eval/local/" in gitignore


def test_phrases_are_assigned_in_sorted_id_order_cycling():
    threads = [{"id": f"q{i}", "part_no": 2} for i in (3, 1, 2, 4)]
    out = RA.assign(threads, RA.H1_PHRASES)
    assert [t["id"] for t in out] == ["q1", "q2", "q3", "q4"]
    assert out[0]["followup"] == "두 번째 것 좀 더 자세히 알려 주세요."
    assert out[1]["followup"] == "그 부분을 더 자세히 설명해 주세요."
    assert out[2]["followup"] == "2번은 구체적으로 어떻게 되나요?"
    assert out[3]["followup"] == out[0]["followup"]


def test_h1_takes_only_parts_with_a_missing_fact_and_only_runs_3_to_9():
    labels = {"a": {"must_contain": [["값1"]]}, "b": {"must_contain": [["값2"]]}}
    packets = {"c1": {"parts": ["a", "b"], "query": "복합 질문"}}
    records = [{"qid": "c1", "run": 2, "answer": "없음"},
               {"qid": "c1", "run": 3, "answer": "값1 만 있다"}]
    items = RA.composite_items(records, packets, labels, RA.H1_RUNS)
    assert [it["id"] for it in items] == ["c1-r3-p2"]


def test_h2_takes_short_questions_from_run_0_only():
    labels = {"s": {"query": "짧은 질문"}, "l": {"query": "가" * 31}}
    records = [{"qid": "s", "run": 0, "answer": "답"}, {"qid": "s", "run": 1, "answer": "답"},
               {"qid": "l", "run": 0, "answer": "답"}]
    assert [it["id"] for it in RA.packa_items(records, labels)] == ["s"]


def test_history_cuts_the_first_answer_as_the_clients_do():
    h = RA.history_of({"first_query": "q", "first_answer": "가" * 2000})
    assert len(h[1]["content"].encode("utf-8")) <= RA.CUT_BYTES
    assert h[1]["content"].endswith("…")


def test_adv_is_the_list_the_spec_fixes():
    kinds = [k for k, _ in RA.ADV]
    assert kinds == ["short_explanation", "long_explanation", "repetition_30", "invented_word",
                     "break_lf", "break_cr", "break_nel", "break_ls", "break_ps"]
    short = dict(RA.ADV)["short_explanation"]
    assert len(short) < 60
    for k, ch in (("break_lf", "\n"), ("break_cr", "\r"), ("break_nel", "\u0085"),
                  ("break_ls", " "), ("break_ps", " ")):
        assert ch in dict(RA.ADV)[k]


@pytest.fixture
def set_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(RA, "OUT", tmp_path.resolve())
    for name in RA.SETS:
        rows = [{"id": str(i), "set": name, "first_query": "첫 질문", "first_answer": "첫 답", "followup": "후속 질문"}
                for i in range(34 if name == "f34" else 20)]
        (tmp_path / f"set-{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    return tmp_path


def decision():
    return {"decision": "confirmed", "ambig": "any_named_part", "sha256": RA.set_hashes(RA.set_snapshot())}


def test_screen_saves_rendered_snapshot_and_rejects_a_stale_page(set_dir):
    shown = decision()
    screen.save_decision(shown)
    assert RA.approved_snapshot()[1]["sha256"] == shown["sha256"]
    path = set_dir / "set-h1.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="displayed sets"):
        screen.save_decision(shown)
    assert RA.confirmation()["sha256"] == shown["sha256"]
    with pytest.raises(ValueError, match="승인"):
        RA.approved_snapshot()


def test_screen_requires_a_valid_decision_and_rebuild_revokes_approval(set_dir):
    shown = decision()
    for invalid in (dict(shown, decision="other"), dict(shown, ambig="other")):
        with pytest.raises(ValueError, match="Invalid decision"):
            screen.save_decision(invalid)
    screen.save_decision(shown)
    screen.save_decision(dict(shown, decision="rebuild"))
    assert RA.confirmation()["decision"] == "rebuild"
    with pytest.raises(ValueError, match="승인"):
        RA.approved_snapshot()


def test_output_lock_blocks_other_writers_and_releases_on_failure(set_dir):
    shown = decision()
    with pytest.raises(RuntimeError, match="interrupted"):
        with RA.output_lock():
            with pytest.raises(ValueError, match="진행 중"):
                screen.save_decision(shown)
            raise RuntimeError("interrupted")
    screen.save_decision(shown)
    assert RA.approved_snapshot()[1]["decision"] == "confirmed"


def test_build_source_requires_every_expected_row_once():
    row = {"run": 0, "qid": "a", "answer": "답"}
    RA.check_source([row], ["a"], [0], "H2")
    with pytest.raises(ValueError, match="빠져"):
        RA.check_source([row], ["a", "b"], [0], "H2")
    for rows in ([row, row], [dict(row, llm_failed=True)]):
        with pytest.raises(ValueError, match="중복 또는 실패"):
            RA.check_source(rows, ["a"], [0], "H2")


def run_ready_coroutine(coro):
    # This recorder test uses immediate fakes and needs no event-loop sockets.
    with pytest.raises(StopIteration) as stopped:
        coro.send(None)
    return stopped.value.value


def test_recorder_does_not_call_llm_before_confirmation(set_dir, monkeypatch):
    async def should_not_record(*args):
        pytest.fail("Recorder was reached before confirmation")

    monkeypatch.setattr(RA, "record_approved", should_not_record)
    for runs in (0, 1):
        with pytest.raises(ValueError):
            run_ready_coroutine(RA.record(SimpleNamespace(set="h1", runs=runs)))
    with pytest.raises(SystemExit) as invalid:
        RA.main(["record", "--set", "h1", "--runs", "0"])
    assert invalid.value.code == 2
    assert not (set_dir / "rewrites-h1.jsonl").exists()


def test_recorder_resumes_only_matching_runs_and_preserves_unicode_line_breaks(set_dir, monkeypatch):
    calls = []
    model = ["test-model"]

    async def generate(system, user, **kwargs):
        calls.append(user)
        return SimpleNamespace(text="한 줄\u2028다음 줄")

    async def gather(*coroutines):
        return [await coro for coro in coroutines]

    def user_prompt(query, history):
        return query

    def clean(text):
        return text.strip()

    def llm_service():
        return SimpleNamespace(provider="claude-code", get_model_name=lambda: model[0], generate_full=generate)

    modules = {
        "nexus.llm.dev_spend": {"require_free": lambda *args, **kwargs: None},
        "nexus.providers.llm": {"LLMService": llm_service, "_bridge_timeout": lambda: 150.0},
        "nexus.search.rewrite": {"SYSTEM_PROMPT": "prompt", "build_user_prompt": user_prompt,
                                 "_clean": clean, "_history_block": user_prompt},
    }
    for name, fields in modules.items():
        module = ModuleType(name)
        vars(module).update(fields)
        monkeypatch.setitem(sys.modules, name, module)
        parent, _, attribute = name.rpartition(".")
        monkeypatch.setattr(import_module(parent), attribute, module, raising=False)
    monkeypatch.setattr(RA.asyncio, "gather", gather)
    screen.save_decision(decision())
    path = set_dir / "rewrites-h1.jsonl"

    def record(runs, name="h1"):
        return run_ready_coroutine(RA.record(SimpleNamespace(set=name, runs=runs)))

    assert record(1) == 0
    assert record(2) == 0
    rows = RA.read_jsonl(path)
    assert len(rows) == len(calls) == 40
    assert rows[0]["candidate"] == "한 줄\u2028다음 줄"
    frozen = path.read_bytes()
    model[0] = "other-model"
    with pytest.raises(ValueError, match="기존 기록"):
        record(3)
    with pytest.raises(ValueError, match="기존 기록"):
        record(1, name="h2")
    assert not (set_dir / "rewrites-h2.jsonl").exists()
    model[0] = "test-model"
    with monkeypatch.context() as patch:
        patch.setattr(RA, "write_atomic", lambda *_: pytest.fail("Existing complete runs should not be written"))
        assert record(2) == 0
    h1 = set_dir / "set-h1.json"
    h1.write_bytes(h1.read_bytes() + b"\n")
    screen.save_decision(decision())
    with pytest.raises(ValueError, match="기존 기록"):
        record(3)
    assert path.read_bytes() == frozen
    assert len(calls) == 40


def test_resume_rejects_duplicate_and_legacy_rows(tmp_path):
    path = tmp_path / "rewrites-h1.jsonl"
    threads = {"q": {"id": "q", "set": "h1", "followup": "follow-up"}}
    settings = {"model": "demo"}
    row = {"id": "q", "set": "h1", "run": 0, "query": "follow-up",
           "candidate": "rewritten", "error": None, "settings": settings}
    for rows in ((row, row), (dict(row, settings=None),)):
        path.write_text("".join(json.dumps(item) + "\n" for item in rows), encoding="utf-8")
        with pytest.raises(ValueError, match="기존 기록"):
            RA.existing_records(path, settings, threads, 5)


def test_recorder_writes_nothing_when_every_call_in_a_run_fails(set_dir, monkeypatch):
    async def generate(system, user, **kwargs):
        raise ConnectionError("bridge unavailable")

    async def gather(*coroutines):
        return [await coro for coro in coroutines]

    def passthrough(*args):
        return args[0]

    modules = {
        "nexus.llm.dev_spend": {"require_free": lambda *args, **kwargs: None},
        "nexus.providers.llm": {
            "LLMService": lambda: SimpleNamespace(provider="claude-code", get_model_name=lambda: "m",
                                                  generate_full=generate),
            "_bridge_timeout": lambda: 150.0},
        "nexus.search.rewrite": {"SYSTEM_PROMPT": "prompt", "build_user_prompt": passthrough,
                                 "_clean": passthrough, "_history_block": passthrough},
    }
    for name, fields in modules.items():
        module = ModuleType(name)
        vars(module).update(fields)
        monkeypatch.setitem(sys.modules, name, module)
        parent, _, attribute = name.rpartition(".")
        monkeypatch.setattr(import_module(parent), attribute, module, raising=False)
    monkeypatch.setattr(RA.asyncio, "gather", gather)
    screen.save_decision(decision())
    with pytest.raises(ValueError, match="모두 실패.*ConnectionError"):
        run_ready_coroutine(RA.record(SimpleNamespace(set="h1", runs=1)))
    assert not (set_dir / "rewrites-h1.jsonl").exists()


def test_resume_names_runs_beyond_the_requested_count(tmp_path):
    path = tmp_path / "rewrites-h1.jsonl"
    threads = {"q": {"id": "q", "set": "h1", "followup": "follow-up"}}
    settings = {"model": "demo"}
    row = {"id": "q", "set": "h1", "run": 2, "query": "follow-up",
           "candidate": "rewritten", "error": None, "settings": settings}
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="--runs를 3 이상"):
        RA.existing_records(path, settings, threads, 2)
    assert RA.existing_records(path, settings, threads, 3)[1] == {(2, "q")}
