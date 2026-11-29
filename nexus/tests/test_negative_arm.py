"""음성 실험군 규칙 (SPEC-nexus-abstention-gate-negative-arm §2.1). DB·LLM 없이 돈다."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus.search.evidence_packet import EvidencePacket, Provenance  # noqa: E402
from scripts import ko_eval_negative_arm as arm  # noqa: E402


def _snip(key: str, text: str):
    return SimpleNamespace(source_uri=f"notion:{key}", doc_title=key, text=text, full_text="")


def _packet(*docs: tuple[str, str]) -> EvidencePacket:
    return EvidencePacket(snippets=[_snip(k, t) for k, t in docs],
                          provenance=[Provenance(doc_rid=k, source_uri=f"notion:{k}") for k, _ in docs])


def _serialise(packet) -> str:
    return "\n".join(s.text for s in packet.snippets)


MC = [["30일"], ["관리자", "운영자"]]


def test_gold_and_every_document_holding_a_required_fact_are_dropped():
    p = _packet(("g", "보관 30일, 관리자만"), ("x", "보관 기간은 30일이다"), ("y", "운영자 권한 표"),
                ("z", "다른 주제"), ("w", "또 다른 주제"))
    c = arm.build("q1", p, ["g"], MC, _serialise)
    assert c.included
    assert [arm.doc_key(s.source_uri) for s in c.packet.snippets] == ["z", "w"]
    assert [arm.doc_key(v.source_uri) for v in c.packet.provenance] == ["z", "w"]
    assert (c.documents, c.dropped_gold, c.dropped_must_contain, c.remaining) == (5, 1, 2, 2)
    assert len(p.snippets) == 5   # 원래 패킷은 그대로


def test_a_label_whose_gold_never_reached_the_packet_is_excluded():
    c = arm.build("q1", _packet(("x", "무관")), ["g"], MC, _serialise)
    assert c.reason == arm.GOLD_NOT_IN_PACKET and c.packet is None


def test_a_label_without_must_contain_cannot_be_checked_and_is_excluded():
    c = arm.build("q1", _packet(("g", "a"), ("x", "b")), ["g"], [], _serialise)
    assert c.reason == arm.NO_MUST_CONTAIN


def test_an_empty_packet_is_excluded_not_judged():
    c = arm.build("q1", _packet(("g", "30일"), ("x", "30일 관리자")), ["g"], MC, _serialise)
    assert c.reason == arm.NO_DOCUMENT_LEFT


def test_an_answer_left_outside_the_documents_excludes_the_label():
    p = _packet(("g", "30일"), ("x", "무관"))
    c = arm.build("q1", p, ["g"], MC, lambda _neg: "코드 값: 30일 · 관리자")
    assert c.reason == arm.ANSWER_STILL_IN_PACKET


def test_one_group_missing_from_a_document_still_drops_it():
    """항목 하나라도 있으면 뺀다 — 둘 다 있어야 빼면 반쪽 답이 남는다."""
    c = arm.build("q1", _packet(("g", "x"), ("x", "관리자만"), ("z", "무관")), ["g"], MC, _serialise)
    assert c.dropped_must_contain == 1 and c.remaining == 1


def test_common_string_flag_is_more_than_half_of_non_gold_documents():
    half = arm.build("q1", _packet(("g", "-"), ("a", "30일"), ("b", "무관")), ["g"], MC, _serialise)
    more = arm.build("q2", _packet(("g", "-"), ("a", "30일"), ("b", "관리자"), ("c", "무관")),
                     ["g"], MC, _serialise)
    assert not half.common_string
    assert more.common_string


def test_full_text_is_what_the_rule_reads_when_present():
    s = SimpleNamespace(source_uri="notion:x", doc_title="x", text="짧은 발췌", full_text="전문에는 30일")
    p = EvidencePacket(snippets=[_snip("g", "-"), s, _snip("z", "무관")])
    c = arm.build("q1", p, ["g"], [["30일"]], _serialise)
    assert c.dropped_must_contain == 1


def test_the_report_lists_ids_by_reason_and_marks_a_small_arm_invalid():
    cases = [arm.build(f"q{i}", _packet(("g", "-"), ("z", "무관")), ["g"], MC, _serialise)
             for i in range(arm.MIN_LABELS - 1)]
    cases.append(arm.build("qx", _packet(("x", "-")), ["g"], MC, _serialise))
    r = arm.arm_report(cases)
    assert len(r["included"]) == arm.MIN_LABELS - 1 and r["valid"] is False
    assert r["excluded"][arm.GOLD_NOT_IN_PACKET] == ["qx"]
    cases.append(arm.build("qy", _packet(("g", "-"), ("z", "무관")), ["g"], MC, _serialise))
    assert arm.arm_report(cases)["valid"] is True
