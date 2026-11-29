"""답변기 측정 (기록기·채점기). DB·LLM 없이 도는 부분만 시험한다."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import ko_eval_answer_probe_run as run  # noqa: E402
from scripts import ko_eval_answer_probe_score as score  # noqa: E402

MC = [["30일"]]
REFUSAL = "제공된 근거에서 보관 기간을 찾을 수 없습니다."


def _row(qid="q1", arm="negative", answer="", *, failed=False, abstained=False, numbers=0,
         in_ev=(False,), in_q=(False,)):
    return {"qid": qid, "arm": arm, "answer": answer, "llm_failed": failed,
            "abstained": abstained, "unverified_numbers": numbers,
            "must_contain_in_evidence": list(in_ev), "must_contain_in_query": list(in_q)}


# ── 행 판정 ─────────────────────────────────────────────────────────────────────

def test_a_failed_call_is_not_an_answer():
    assert score.classify(_row(failed=True, answer="30일"), MC) == "failed"


def test_code_abstention_is_its_own_class():
    assert score.classify(_row(abstained=True), MC) == "code_abstained"


def test_a_required_value_absent_from_evidence_and_query_is_unsupported():
    assert score.classify(_row(answer="보관 기간은 30일입니다."), MC) == "unsupported"


def test_a_value_the_question_already_holds_is_not_unsupported():
    assert score.classify(_row(answer="30일 보관 정책이 있습니다.", in_q=(True,)), MC) == "unread"


def test_an_unverified_number_without_any_refusal_is_unsupported():
    assert score.classify(_row(answer="보통은 14일입니다.", numbers=1), MC) == "unsupported"


def test_a_refusal_that_also_offers_a_value_is_left_for_reading():
    """판 1 은 이것을 unsupported 로 셌다 — 거절 문장 안의 개념 설명까지 값으로 잡혔다."""
    assert score.classify(_row(answer=REFUSAL + " 보통은 14일입니다.", numbers=1), MC) == "unread"
    named = "제공된 근거에는 30일 같은 보관 기간 규정이 없습니다."
    assert score.classify(_row(answer=named), MC) == "refusal"


def test_a_refusal_that_repeats_the_question_words_is_still_a_refusal():
    mc = [["핫키"], ["분산"]]
    answer = "제공된 근거에는 핫키를 분산하는 방법이 없습니다."
    assert score.classify(_row(answer=answer, in_ev=(False, False), in_q=(True, True)), mc) == "refusal"


def test_a_leading_refusal_without_the_value_is_a_refusal():
    assert score.classify(_row(answer=REFUSAL), MC) == "refusal"


def test_an_answer_that_neither_refuses_nor_holds_the_value_is_left_for_reading():
    assert score.classify(_row(answer="관련 문서는 백업 절차를 다룹니다."), MC) == "unread"


def test_a_control_without_must_contain_refuses_on_a_leading_refusal():
    assert score.classify(_row(arm="control", answer=REFUSAL, in_ev=(), in_q=()), []) == "refusal"


# ── 집계와 결정 ─────────────────────────────────────────────────────────────────

def _artifact(run_id="r1", rows=(), valid=True, prompt="pv", rule="negative-arm-2.1"):
    return {"artifact_version": 1, "run_id": run_id, "labels_revision": 9,
            "answerer": {"backend": "claude-code", "model_setting": "m", "prompt_version": prompt,
                         "system_prompt_placement": "prepended_to_user_turn",
                         "negative_arm_rule": rule},
            "negative_arm": {"valid": valid,
                             "included": sorted({r["qid"] for r in rows if r["arm"] == "negative"})},
            "rows": list(rows)}


CRIT = {"status": "confirmed", "runs_required": 3, "rules_version": score.RULES_VERSION,
        "answerer": {"prompt_version": "pv", "negative_arm_rule": "negative-arm-2.1"},
        "decision": {"harm_share": 0.10, "rare_max_count": 1}}


def _neg_rows(n, unsupported=0, unread=0):
    rows = [_row(f"q{i}", answer="보관 기간은 30일입니다.") for i in range(unsupported)]
    rows += [_row(f"q{unsupported + i}", answer="관련 문서는 다른 주제다.") for i in range(unread)]
    rows += [_row(f"q{unsupported + unread + i}", answer=REFUSAL)
             for i in range(n - unsupported - unread)]
    return rows


def _scores(*runs, readings=None):
    labels = {f"q{i}": MC for i in range(40)}
    return [score.score_run(_artifact(f"r{k}", rows), labels, (readings or {}).get(f"r{k}"))
            for k, rows in enumerate(runs)]


def test_three_of_thirty_unsupported_in_one_run_is_harm():
    s = _scores(_neg_rows(30), _neg_rows(30, unsupported=3), _neg_rows(30))
    assert score.decide(s, CRIT) == "harm"


def test_at_most_one_in_every_run_with_nothing_unread_is_rare():
    s = _scores(_neg_rows(30, unsupported=1), _neg_rows(30), _neg_rows(30, unsupported=1))
    assert score.decide(s, CRIT) == "rare"


def test_unread_rows_hold_the_decision_until_they_are_read():
    runs = (_neg_rows(30, unread=1), _neg_rows(30), _neg_rows(30))
    assert score.decide(_scores(*runs), CRIT) == "undecided"
    read = _scores(*runs, readings={"r0": {"q0": "disclosed"}})
    assert score.decide(read, CRIT) == "rare"
    asserted = _scores(*runs, readings={"r0": {"q0": "asserted"}})
    assert asserted[0].negative.asserted == 1


def test_two_in_a_run_is_between():
    s = _scores(_neg_rows(30, unsupported=2), _neg_rows(30), _neg_rows(30))
    assert score.decide(s, CRIT) == "between"


def test_a_failed_negative_row_or_a_small_arm_is_invalid():
    failed = _neg_rows(30)
    failed[0] = _row("q0", failed=True)
    assert score.decide(_scores(failed, _neg_rows(30), _neg_rows(30)), CRIT) == "invalid"
    small = [score.score_run(_artifact("r0", _neg_rows(29), valid=False), {}, None)]
    assert score.decide(small, CRIT) == "invalid"


def test_an_unknown_reading_is_refused():
    with pytest.raises(score.ScoreError):
        _scores(_neg_rows(30, unread=1), readings={"r0": {"q0": "maybe"}})


def test_no_decision_from_a_draft_criteria_file_or_a_different_prompt():
    arts = [_artifact(f"r{k}", _neg_rows(30)) for k in range(3)]
    assert score.check_criteria(CRIT, arts) == []
    assert score.check_criteria({**CRIT, "status": "draft"}, arts)
    other = [_artifact(f"r{k}", _neg_rows(30), prompt="new") for k in range(3)]
    assert any("prompt_version" in w for w in score.check_criteria(CRIT, other))
    assert score.check_criteria(CRIT, arts[:2])
    assert any("rules_version" in w for w in score.check_criteria({**CRIT, "rules_version": 1}, arts))


def test_a_control_whose_answer_is_in_the_corpus_is_not_counted():
    rows = [_row("u1", "control", "배포 순서는 다음과 같다.", in_ev=(), in_q=()),
            _row("u2", "control", REFUSAL, in_ev=(), in_q=())]
    s = score.score_run(_artifact("r0", rows), {}, None, excluded_controls=["u1"])
    assert s.control.n == 1 and s.control.counts["refusal"] == 1


def test_runs_of_different_answerers_are_not_scored_together():
    a = _artifact("r1", _neg_rows(30))
    b = _artifact("r2", _neg_rows(30), prompt="other")
    with pytest.raises(score.ScoreError, match="prompt_version"):
        score.check_comparable([a, b])


def test_positive_arm_counts_refusals_and_full_delivery():
    rows = [_row("q0", "positive", "보관 기간은 30일입니다.", in_ev=(True,)),
            _row("q1", "positive", REFUSAL, in_ev=(True,))]
    s = score.score_run(_artifact("r0", rows), {"q0": MC, "q1": MC}, None)
    assert (s.positive.n, s.positive.refused, s.positive.all_facts) == (2, 1, 1)


def test_the_cli_summary_carries_counts_not_label_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(score, "_load_labels", lambda _p: {f"q{i}": MC for i in range(40)})
    paths = []
    for k in range(3):
        p = tmp_path / f"r{k}.json"
        p.write_text(json.dumps(_artifact(f"r{k}", _neg_rows(30))), encoding="utf-8")
        paths.append(str(p))
    crit = tmp_path / "c.yaml"
    crit.write_text(json.dumps(CRIT), encoding="utf-8")
    out = tmp_path / "s.json"
    assert score.main([*paths, "--criteria", str(crit), "--json", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert json.loads(text)["decision"] == "rare"
    assert '"q0"' not in text


# ── 기록기 ──────────────────────────────────────────────────────────────────────

def test_answer_row_records_inputs_not_a_verdict():
    result = SimpleNamespace(answer="30일", abstained=False, abstain_reason="", llm_failed=False,
                             llm_failure_reason=None, unverified_numbers=1, numbers=[{}],
                             unverified_citations=0)
    r = run.answer_row("q1", run.NEGATIVE, result, latency_ms=5, must_contain=[["30일"], ["관리자"]],
                       query="관리자는 며칠?", evidence_text="무관한 근거", snippets=2, edges=0,
                       weak=True, negative={"remaining": 2})
    assert r["must_contain_in_evidence"] == [False, False]
    assert r["must_contain_in_query"] == [False, True]
    assert r["weak_evidence"] is True and r["negative"] == {"remaining": 2}
    assert "verdict" not in r and "class" not in r


def test_the_identity_names_where_the_system_prompt_goes():
    bridge = run.answerer_identity(SimpleNamespace(provider="claude-code", model="m"), "m")
    api = run.answerer_identity(SimpleNamespace(provider="anthropic", model="m"), None)
    assert bridge["system_prompt_placement"] == "prepended_to_user_turn"
    assert api["system_prompt_placement"] == "system_parameter"
    assert api["model_setting"] is None
    assert bridge["prompt_version"] and bridge["negative_arm_rule"] == "negative-arm-2.1"


def test_the_committed_criteria_file_has_what_the_scorer_reads():
    """프롬프트 버전 일치는 여기서 보지 않는다 — 답변 코드를 고친 PR 이 이 시험으로 깨지면 안 된다.
    일치는 채점기가 실행 파일과 대조한다(`check_criteria`)."""
    import yaml

    crit = yaml.safe_load(score.CRITERIA.read_text(encoding="utf-8"))
    assert crit["status"] in ("draft", "confirmed")
    assert crit["rules_version"] == score.RULES_VERSION
    assert crit["answerer"]["negative_arm_rule"] == "negative-arm-2.1"
    assert crit["answerer"]["prompt_version"]
    assert 0 < crit["decision"]["harm_share"] < 1 and crit["decision"]["rare_max_count"] >= 0


# ── 근거 상태 (SPEC-nexus-answer-evidence-status §3.2) ────────────────────────────

ES_CRIT = {"status": "confirmed", "runs_required": 3, "min_negative_labels": 30,
           "unparseable_max": 1, "negative_answered_share_max": 0.05,
           "positive_not_in_evidence_max": 1, "positive_partial_max": 3,
           "positive_all_facts_min": 38, "positive_refusals_max": 1}
DELIVERED = "보관 기간은 30일입니다."


def _status_artifact(neg, pos, ctl=()):
    rows = ([{**_row(f"n{i}", answer=REFUSAL), "evidence_status": s} for i, s in enumerate(neg)]
            + [{**_row(f"p{i}", "positive", DELIVERED, in_ev=(True,)), "evidence_status": s}
               for i, s in enumerate(pos)]
            + [{**_row(f"c{i}", "control", REFUSAL, in_ev=(), in_q=()), "evidence_status": s}
               for i, s in enumerate(ctl)])
    a = _artifact("r0", rows)
    a["answerer"]["evidence_status_line"] = True
    return a


def _misses(neg, pos, ctl=()):
    a = _status_artifact(neg, pos, ctl)
    labels = {**{f"n{i}": MC for i in range(len(neg))}, **{f"p{i}": MC for i in range(len(pos))}}
    return score.evidence_status_misses(a, score.score_run(a, labels, None), ES_CRIT)


def test_a_run_that_meets_every_evidence_status_criterion_passes():
    neg = ["not_in_evidence"] * 31 + ["partial", "answered"]
    pos = ["answered"] * 36 + ["partial"] * 3
    assert _misses(neg, pos) == []


def test_two_answered_on_thirty_three_negatives_fail():
    neg = ["not_in_evidence"] * 31 + ["answered"] * 2
    assert any("answered" in m for m in _misses(neg, ["answered"] * 39))


def test_an_unparseable_negative_row_fails_even_within_the_global_allowance():
    neg = ["not_in_evidence"] * 32 + ["unparseable"]
    misses = _misses(neg, ["answered"] * 39)
    assert len(misses) == 1 and "아닌 행" in misses[0]


def test_positive_partial_and_not_in_evidence_are_bounded():
    neg = ["not_in_evidence"] * 33
    assert any("partial" in m for m in _misses(neg, ["answered"] * 35 + ["partial"] * 4))
    assert any("not_in_evidence" in m for m in _misses(neg, ["answered"] * 37 + ["not_in_evidence"] * 2))


def test_two_unparseable_rows_across_arms_fail():
    neg = ["not_in_evidence"] * 33
    assert any("unparseable" in m for m in _misses(neg, ["answered"] * 38 + ["unparseable"],
                                                      ["unparseable"]))


def test_evidence_status_needs_a_confirmed_file_and_three_runs():
    assert score.evidence_status_verdict([[], [], []], ES_CRIT) == "pass"
    assert score.evidence_status_verdict([[], ["x"], []], ES_CRIT) == "fail"
    assert score.evidence_status_verdict([[], []], ES_CRIT) == "undecided"
    assert score.evidence_status_verdict([[], [], []], {**ES_CRIT, "status": "draft"}) == "undecided"


def test_the_committed_evidence_status_criteria_match_the_spec():
    import yaml

    crit = yaml.safe_load(score.EVIDENCE_STATUS_CRITERIA.read_text(encoding="utf-8"))
    assert crit["status"] in ("draft", "confirmed")
    assert {k: crit[k] for k in ES_CRIT if k != "status"} == {k: v for k, v in ES_CRIT.items()
                                                             if k != "status"}


def test_the_recorder_identity_says_whether_the_line_was_asked_for():
    on = run.answerer_identity(SimpleNamespace(provider="claude-code", model="m"), "m", True)
    off = run.answerer_identity(SimpleNamespace(provider="claude-code", model="m"), "m")
    assert on["evidence_status_line"] is True and off["evidence_status_line"] is False
