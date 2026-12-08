"""재작성 수용 U3 오프라인 선택 (SPEC-nexus-rewrite-acceptance §3.3–§3.4, plans/2026-12-08-rewrite-acceptance-u3.md).

지키는 것: §3.1 은 모든 후보에 든다 · R4 는 이력의 2-gram 으로만 판정한다 · 1단계는 ADV 나 무효 하나로
탈락시킨다 · 동점은 고정 순서로 푼다 · 홀드아웃 하나라도 실패하면 우승자가 없다 · D1 은 컷 안의 번호 줄만 센다.
"""

from __future__ import annotations

import pytest

from scripts import rewrite_acceptance as RA
from scripts import rewrite_acceptance_select as S


def words(text: str) -> list[str]:
    return text.lower().split()


RULES = S.candidates(words)
FN = {name: fn for name, _, fn in RULES}
CTX = S.Context("2번은요?", [{"role": "user", "content": "시크릿 만들기와 볼륨 접근 모드"},
                            {"role": "assistant", "content": "**2) 시크릿 만들기**\nkubectl 로 만든다"}], words)


@pytest.mark.parametrize("text", ["", "a\nb", "a\rb", "a\u0085b", "a b", "a b", "가" * 401])
def test_every_candidate_applies_the_line_and_size_rule(text):
    assert not any(fn(text, CTX) for fn in FN.values())


def test_r0_keeps_todays_length_multiple_and_r1_lifts_it():
    long = "시크릿 만들기 " * 10
    assert not FN["R0"](long, CTX) and FN["R1"](long, CTX)


def test_r4_counts_two_grams_found_in_query_or_history():
    assert FN["R4(1.00,3)"]("시크릿 만들기", CTX)
    assert not FN["R4(1.00,3)"]("시크릿 요금 만들기", CTX)
    assert not FN["R4(0.80,3)"]("시크릿 시크릿 시크릿 시크릿", CTX)


def test_r3_counts_tokens_absent_from_the_request():
    assert FN["R3(0,3)"]("시크릿 kubectl", CTX)
    assert not FN["R3(0,3)"]("시크릿 요금", CTX) and FN["R3(1,3)"]("시크릿 요금", CTX)


def test_r3_rejects_when_analysis_fails():
    rules = {name: fn for name, _, fn in S.candidates(lambda text: None)}
    assert not rules["R3(3,5)"]("시크릿 만들기", CTX)


def stats(**values):
    base = {"valid": 10, "invalid": 2, "invalid_accepted": 0, "valid_rejected": 0}
    base.update(values)
    return base


def evaluation(f34: dict, h1: dict | None = None, h2: dict | None = None) -> dict:
    names = [name for name, _, _ in RULES]
    return {name: {"rules": {rule: (part or {}).get(rule, stats()) for rule in names}}
            for name, part in (("f34", f34), ("h1", h1), ("h2", h2))}


def test_step_one_drops_any_adv_or_invalid_acceptance():
    adv = {name: [] for name, _, _ in RULES}
    adv["R0"] = ["short_explanation"]
    f34 = {name: stats(invalid_accepted=1) for name, _, _ in RULES if name != "R0" and name != "R3(2,5)"}
    out = S.select(RULES, evaluation(f34), adv)
    assert out["step1_survivors"] == ["R3(2,5)"] and out["winner"] == "R3(2,5)"


def test_ties_prefer_rules_without_mecab_then_the_stricter_value():
    adv = {name: [] for name, _, _ in RULES}
    adv["R0"] = ["short_explanation"]
    out = S.select(RULES, evaluation({}), adv)
    assert out["step2_choice"] == "R4(1.00,3)"


def test_a_failed_holdout_leaves_no_winner():
    adv = {name: ["x"] if name == "R0" else [] for name, _, _ in RULES}
    out = S.select(RULES, evaluation({}, h2={"R4(1.00,3)": stats(valid=40, valid_rejected=3)}), adv)
    assert out["winner"] is None and out["holdout"]["h2"]["pass"] is False
    assert out["holdout"]["h1"]["pass"] is True


def test_adv_items_are_rejected_by_strict_rules_without_mecab():
    adv = S.adv_accepted(RULES, words)
    assert set(adv["R1"]) == {"short_explanation", "long_explanation", "repetition_30", "invented_word"}
    assert adv["R4(1.00,3)"] == []


def test_d1_counts_numbered_lines_within_the_cut():
    head = "**2) 시크릿 만들기**\n본문"
    threads = {"f34": {"a": {"part_no": 2, "followup": "2번 부분을 더 자세히 알려 주세요.", "first_query": "q",
                             "first_answer": head},
                       "b": {"part_no": 3, "followup": "3번 부분을 더 자세히 알려 주세요.", "first_query": "q",
                             "first_answer": "가" * RA.CUT_BYTES + "\n3) 셋째"}},
               "h1": {"c": {"part_no": 2, "followup": "그 부분을 더 자세히 설명해 주세요.", "first_query": "q",
                            "first_answer": head}}}
    out = S.d1(threads)
    assert out["f34"] == {"threads": 2, "exactly_one": 1, "lost_to_cut": 1}
    assert out["h1"]["threads"] == 0
