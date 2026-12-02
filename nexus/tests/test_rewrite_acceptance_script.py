"""재작성 본문 기록 스크립트 (SPEC-nexus-rewrite-acceptance U1).

지키는 것 셋: 기록은 정해진 폴더 밖에 쓰지 않는다(§5 I8) · 세트는 손으로 고르지 않고 정해진
문장을 돌아가며 붙인다(§3.2) · ADV 는 SPEC §3.3 이 적은 그대로다.
"""

from __future__ import annotations

import pytest

from scripts import rewrite_acceptance as RA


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
