"""라벨 붙은 출처 줄 — SPEC-nexus-citation-shape-tolerance §4.

`출처: [제목] [제목]` 처럼 라벨 뒤에 대괄호만 있는 줄은 (1) 끝에 오면 출처 블록이고 (2) 그 괄호는
인용이라 해소 실패가 미검증으로 잡힌다. 검증기와 블록 규칙이 **같은 판정 하나**를 쓴다.
"""

from __future__ import annotations

import pytest

from nexus.llm import answer_format as F
from nexus.llm import prompts as P
from nexus.llm.citations import validate_citations
from nexus.search.citation_syntax import is_labelled_sources_line
from nexus.search.format_compliance import split_sources, visible_chars


def _packet(*titles: str):
    from nexus.search.evidence_packet import EvidencePacket, EvidenceSnippet
    return EvidencePacket(snippets=[EvidenceSnippet(
        chunk_rid=f"c{i}", doc_rid=f"d{i}", doc_title=t, section_path="1절",
        source_uri="u", text="본문", score=0.0, classification="INTERNAL")
        for i, t in enumerate(titles)])


def _entries(text: str, packet) -> list[tuple[str, str, bool]]:
    return [(c.title, c.section, c.verified) for c in validate_citations(text, packet).citations]


# ── I3 술어 ───────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("line", ["출처: [A] [B]", "**출처:** [A]", "- 참고: [A], [B]", "Source : [A]",
                                  "출처: [출처: A] [B]"])
def test_labelled_lines(line):
    assert is_labelled_sources_line(line)


@pytest.mark.parametrize("line", ["참고: 이 값은 [선택] 사항입니다", "출처: [A] (2절)", "출처: [A] / [B]",
                                  "source: [A]", "출처：[A]", "> 출처: [A]", "출처: []", "출처: [ ]",
                                  "출처: [A](https://example.com)", "출처:", "[A] [B]"])
def test_not_labelled_lines(line):
    assert not is_labelled_sources_line(line)


# ── I4 검증기 ─────────────────────────────────────────────────────────────────────────────

def test_resolved_bracket_on_a_labelled_line_is_one_verified_entry():
    assert _entries("본문.\n\n출처: [A]", _packet("A")) == [("A", "", True)]


@pytest.mark.parametrize("text", ["본문.\n\n출처: [없는 문서]", "앞.\n출처: [없는 문서]\n뒤 문장이 이어진다."])
def test_unresolved_bracket_on_a_labelled_line_is_unverified(text):
    r = validate_citations(text, _packet("A"))
    assert [(c.title, c.verified) for c in r.citations] == [("없는 문서", False)]
    assert r.unverified_count == 1


def test_prefixed_unresolved_on_a_labelled_line_is_counted_once():
    r = validate_citations("본문.\n\n출처: [출처: 없는 문서]", _packet("A"))
    assert r.unverified_count == 1 and len(r.citations) == 1


def test_identical_unresolved_brackets_give_one_entry():
    assert validate_citations("본문.\n\n출처: [없는 문서] [없는 문서]", _packet("A")).unverified_count == 1


def test_title_with_underscores_resolves_on_a_labelled_line():
    assert _entries("본문.\n\n출처: [__init__ 설명]", _packet("__init__ 설명")) == [("__init__ 설명", "", True)]


def test_unlabelled_unresolved_bracket_still_adds_nothing():
    assert validate_citations("체크: [없는 문서] 를 보라.", _packet("A")).citations == []


def test_labelled_line_after_an_unclosed_bracket_is_still_checked():
    r = validate_citations("앞에 [닫히지 않음\n\n출처: [없는 문서]", _packet("A"))
    assert [(c.title, c.verified) for c in r.citations] == [("없는 문서", False)]


@pytest.mark.parametrize("titles,expect", [
    ((), [("없는 문서", "", False)]),
    (("없는 문서",), [("없는 문서", "", True)]),
])
def test_prefixed_tail_after_an_unclosed_prefixed_opener(titles, expect):
    text = "[출처: 미완성\n\n출처: [출처: 없는 문서]"
    assert _entries(text, _packet("A", *titles)) == expect
    body, sources = split_sources(text)
    assert sources.strip() == "출처: [출처: 없는 문서]"


def test_space_after_the_bracket_is_still_checked():
    assert validate_citations("본문.\n\n출처: [ 출처: 없는 문서]", _packet("A")).unverified_count == 1


def test_markup_inside_the_bracket_does_not_make_a_real_source_unverified():
    r = validate_citations("본문.\n\n출처: [**출처:** A]", _packet("A"))
    assert [(c.title, c.verified) for c in r.citations] == [("A", True)] and r.unverified_count == 0
    r = validate_citations("본문.\n\n출처: [**A**]", _packet("A"))
    assert r.unverified_count == 0


def test_pass_one_entry_is_kept_and_pass_three_adds_the_resolved_one():
    got = _entries("본문.\n\n출처: [출처: **A**]", _packet("A"))
    assert got[0] == ("**A**", "", False), "1단계의 미검증 항목은 그대로 남는다(I1)"
    assert ("A", "", True) in got[1:]


def test_middle_labelled_line_and_mixed_line_in_one_input():
    text = "앞.\n출처: [없는 문서 1]\n중간 문장.\n출처: [없는 문서 2] 설명\n끝."
    r = validate_citations(text, _packet("A"))
    assert [(c.title, c.verified) for c in r.citations] == [("없는 문서 1", False)]
    assert split_sources(text)[1] == ""


def test_copied_labelled_line_from_evidence_is_reported():
    assert validate_citations("답.\n\n참고: [외부 문서]", _packet("A")).unverified_count == 1


def test_mixed_lines_keep_their_existing_entries():
    assert _entries("본문.\n출처: [A] 설명", _packet("A")) == [("A", "", True)]
    r = validate_citations("본문.\n출처: [출처: 없는 문서] 설명", _packet("A"))
    assert r.unverified_count == 1
    for t in ("본문.\n출처: [A] 설명", "본문.\n출처: [출처: 없는 문서] 설명"):
        assert split_sources(t)[1] == ""


def test_old_list_is_a_prefix_of_the_new_list():
    text = "하나 [출처: A, 1절]. 둘 [B].\n\n출처: [C] [없는 문서]"
    got = _entries(text, _packet("A", "B", "C"))
    assert got[:2] == [("A", "1절", True), ("B", "", True)]
    assert got[2:] == [("C", "", True), ("없는 문서", "", False)]


# ── I5 / I6 블록 ──────────────────────────────────────────────────────────────────────────

def test_labelled_tail_line_is_a_block():
    text = "결론입니다.\n\n출처: [A] [B]"
    body, sources = split_sources(text)
    assert body == "결론입니다." and sources.strip() == "출처: [A] [B]" and body + sources == text
    assert F.has_sources_line(sources)


@pytest.mark.parametrize("text", ["결론입니다.\n\n[A] [B]", "결론입니다.\n\n출처: [A] [B]\n이어지는 문장.",
                                  "결론입니다.\n\n(출처: A) (출처: B)", "결론은 [A] 입니다."])
def test_not_a_block(text):
    body, sources = split_sources(text)
    assert sources == "" and body == text


def test_unlabelled_emphasised_prefix_line_stays_as_today():
    text = "결론입니다.\n\n[**출처:** 없는 문서]"
    body, sources = split_sources(text)
    assert sources.strip() == "[**출처:** 없는 문서]"
    assert not F.has_sources_line(sources)
    assert validate_citations(text, _packet("A")).citations == []


def test_labelled_emphasised_prefix_line_now_reports_a_sources_line():
    text = "결론입니다.\n\n출처: [**출처:** A]"
    assert F.has_sources_line(split_sources(text)[1])


@pytest.mark.parametrize("tail", ["출처: [출처: A] [출처: B]", "[출처: A] [출처: B]", "**출처:** [출처: A]",
                                  "- 출처: [출처: A]", "[출처: A]\n[출처: B]"])
def test_the_five_existing_block_shapes_are_still_found(tail):
    text = f"결론입니다.\n\n{tail}"
    body, sources = split_sources(text)
    assert body == "결론입니다." and F.has_sources_line(sources)


def test_sources_line_without_brackets_is_still_false():
    assert not F.has_sources_line(split_sources("결론입니다.\n\n출처: A 문서, B 문서")[1])


# ── I8 줄이기 ─────────────────────────────────────────────────────────────────────────────

class _Usage:
    input_tokens = output_tokens = 0
    cost_usd = 0.0
    model = "t"


class _Res:
    def __init__(self, text):
        self.text, self.usage = text, _Usage()


class _PickLLM:
    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    async def generate_full(self, system, user):
        self.calls += 1
        return _Res(self.reply)


def _keep_all_but(body: str, drop: str) -> str:
    units = P.split_units(body)
    keep = [i + 1 for i, u in enumerate(units) if drop not in u.text]
    assert len(keep) == len(units) - 1, [u.text for u in units]
    return '{"keep": [' + ", ".join(map(str, keep)) + "]}"


async def _shorten(text: str, cap: int, reply: str, *titles: str):
    return await F.shorten(text, P.AnswerProfile("t", cap), _PickLLM(reply), _packet(*titles),
                           weak_evidence=False, settings=F.AnswerSettings(True, 5))


@pytest.mark.asyncio
async def test_over_the_cap_only_because_of_the_tail_line_is_not_needed():
    body = "결론입니다." + "가" * 50
    text = f"{body}\n\n출처: [{'긴 제목 ' * 10}]"
    cap = visible_chars(body) + 1
    llm = _PickLLM("{}")
    r = await F.shorten(text, P.AnswerProfile("t", cap), llm, _packet("A"), weak_evidence=False,
                        settings=F.AnswerSettings(True, 5))
    assert r.outcome == "not_needed" and llm.calls == 0


@pytest.mark.asyncio
async def test_inline_citation_covered_by_a_labelled_tail_line_may_go():
    filler = "설명" * 60
    text = f"결론입니다.\n\n지울 문장 [출처: A] {filler}.\n\n남을 문장.\n\n출처: [A]"
    body = split_sources(text)[0]
    r = await _shorten(text, visible_chars(body) - 10, _keep_all_but(body, "지울 문장"), "A")
    assert r.outcome == "shortened" and "지울 문장" not in r.text


@pytest.mark.asyncio
async def test_a_different_section_in_the_block_does_not_protect():
    filler = "설명" * 60
    text = f"결론입니다.\n\n지울 문장 [출처: A, 2절] {filler}.\n\n남을 문장.\n\n출처: [A]"
    body = split_sources(text)[0]
    r = await _shorten(text, visible_chars(body) - 10, _keep_all_but(body, "지울 문장"), "A")
    assert r.outcome == "rejected_citation" and r.text == text


@pytest.mark.asyncio
async def test_a_deletion_that_releases_a_citation_is_rejected():
    text = "Intro.\n\n[미완성 " + "설명" * 30 + "\n\nKeep [A]."
    body = split_sources(text)[0]
    r = await _shorten(text, visible_chars(body) - 5, _keep_all_but(body, "[미완성"), "A")
    assert r.outcome == "rejected_citation" and r.text == text


@pytest.mark.asyncio
async def test_deleting_a_closing_bracket_that_hides_the_block_is_rejected():
    text = "Intro.\n\n[출처: X " + "설명" * 30 + "\n]\n\n[출처: B]"
    body = split_sources(text)[0]
    units = P.split_units(body)
    drop = next(u.text for u in units if u.text.strip() == "]")
    r = await _shorten(text, visible_chars(body) - 1, _keep_all_but(body, drop), "B")
    assert r.outcome == "rejected_citation" and r.text == text


@pytest.mark.asyncio
async def test_a_deletion_that_changes_an_unverified_title_is_rejected():
    text = "Intro.\n\n[출처: X " + "설명" * 30 + "\nRemove this line\n]"
    body = split_sources(text)[0]
    r = await _shorten(text, visible_chars(body) - 1, _keep_all_but(body, "Remove this line"), "A")
    assert r.outcome == "rejected_citation" and r.text == text


@pytest.mark.asyncio
async def test_a_middle_labelled_line_that_becomes_the_tail_is_counted_as_the_block():
    filler = "설명" * 60
    text = f"결론입니다.\n\n출처: [A]\n\n지울 문장 {filler}."
    assert split_sources(text)[1] == "", "중간에 있을 때는 본문이다"
    body = split_sources(text)[0]
    r = await _shorten(text, visible_chars(body) - 10, _keep_all_but(body, "지울 문장"), "A")
    assert r.outcome == "shortened"
    assert r.text.rstrip().endswith("출처: [A]")
    fmt = F.format_report(r.text, P.AnswerProfile("t", visible_chars(body) - 10), shortened=True,
                          outcome=r.outcome)
    assert fmt["sources_line"] is True and fmt["visible_chars"] == visible_chars("결론입니다.")
    assert [(c.title, c.verified) for c in validate_citations(r.text, _packet("A")).citations] == [("A", True)]


@pytest.mark.asyncio
async def test_a_span_cut_by_the_splitter_never_changes_the_report():
    text = "결론입니다 " + "설명" * 40 + ".\n\n앞 [출처: A `[`] X. Y] 뒤 " + "설명" * 40 + "."
    body = split_sources(text)[0]
    units = P.split_units(body)
    for drop in range(len(units)):
        keep = [i + 1 for i in range(len(units)) if i != drop]
        reply = '{"keep": [' + ", ".join(map(str, keep)) + "]}"
        r = await _shorten(text, visible_chars(body) - 1, reply, "A")
        if r.outcome == "shortened":
            assert F._full_report_kept(text, r.text, _packet("A"))
        else:
            assert r.text == text
