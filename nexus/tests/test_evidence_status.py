"""답변 첫 줄의 근거 상태 (SPEC-nexus-answer-evidence-status). DB·LLM 없이 돈다."""

from __future__ import annotations

import itertools
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus.llm import evidence_status as es  # noqa: E402
from nexus.llm.answer import generate_answer  # noqa: E402
from nexus.llm.prompts import (  # noqa: E402
    EVIDENCE_STATUS_RULE, SYSTEM_PROMPT, build_prompts, build_system_prompt)

# ── 판정 규칙 ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value", es.VALUES)
def test_each_value_is_read_and_the_line_is_removed(value):
    assert es.parse(f"STATUS: {value}\n답입니다.") == (value, "답입니다.")


def test_blank_lines_and_surrounding_spaces_before_the_line_are_allowed():
    assert es.parse("\n\n  STATUS: partial  \r\n첫째는 근거에 있다.") == ("partial", "첫째는 근거에 있다.")


@pytest.mark.parametrize("line", [
    "status: answered",            # 대소문자
    "**STATUS: answered**",        # 마크다운
    "STATUS: Answered",
    "STATUS:answered",             # 공백 없음
    "STATUS: answered.",
    "상태: answered",
    "STATUS: unknown",
    "답부터 씁니다.",               # 상태 줄 없음
])
def test_anything_else_is_unparseable_and_the_text_is_untouched(line):
    text = f"{line}\n본문."
    assert es.parse(text) == (es.UNPARSEABLE, text)


def test_a_status_line_after_the_first_non_empty_line_is_not_read():
    text = "먼저 답합니다.\nSTATUS: answered\n"
    assert es.parse(text) == (es.UNPARSEABLE, text)


def test_a_one_line_answer_that_is_only_the_status_line_is_read():
    assert es.parse("STATUS: not_in_evidence") == ("not_in_evidence", "")


def test_a_first_line_that_ends_past_the_budget_is_unparseable():
    text = "STATUS: answered" + " " * 80 + "\n본문"
    assert es.parse(text) == (es.UNPARSEABLE, text)


# ── 스트림과 JSON 이 같은 답을 낸다 ─────────────────────────────────────────────

OUTPUTS = [
    "STATUS: answered\n답입니다. [출처: 문서, 절]",
    "\n  STATUS: partial\n둘째는 근거에 없습니다.",
    "STATUS: not_in_evidence\n제공된 문서에서 해당 정보를 찾을 수 없습니다.",
    "STATUS: not_in_evidence",
    "**STATUS: answered**\n본문",
    "상태 줄 없이 바로 답합니다.\n둘째 줄.",
    "줄바꿈 없는 긴 답 " * 20,
    "STATUS: answered" + " " * 70 + "\n본문",
    "",
]


def _stream(text: str, size: int) -> tuple[str, str]:
    s = es.StreamSplitter()
    shown = "".join(s.feed(text[i:i + size]) for i in range(0, len(text), size)) + s.finish()
    return s.status, shown


@pytest.mark.parametrize("text, size", list(itertools.product(OUTPUTS, (1, 3, 7, 25, 1000))))
def test_stream_and_json_give_the_same_status_and_text(text, size):
    status, shown = es.parse(text)
    assert _stream(text, size) == (status, shown)


def test_the_stream_releases_held_text_once_the_budget_is_spent():
    s = es.StreamSplitter(budget=10)
    assert s.feed("가" * 5) == ""
    assert s.feed("나" * 6) == "가" * 5 + "나" * 6
    assert s.status == es.UNPARSEABLE
    assert s.feed("다") == "다"


# ── 프롬프트 ────────────────────────────────────────────────────────────────────

def test_the_rule_is_off_by_default_and_the_live_prompt_is_unchanged():
    assert build_system_prompt() == SYSTEM_PROMPT
    assert EVIDENCE_STATUS_RULE not in build_prompts("q", "e")[0]


def test_asking_for_the_line_appends_the_rule_last():
    system = build_prompts("q", "e", weak_evidence=True, evidence_status_line=True)[0]
    assert system.endswith(EVIDENCE_STATUS_RULE)


def test_the_rule_spells_every_value_the_parser_reads():
    for value in es.VALUES:
        assert f"`STATUS: {value}`" in EVIDENCE_STATUS_RULE


# ── 답변 생성 ───────────────────────────────────────────────────────────────────

@dataclass
class _Snip:
    doc_title: str = "문서"
    section_path: str = "절"
    text: str = "본문"
    chunk_rid: str = "c"
    source_uri: str = "u"
    score: float = 0.9
    doc_type: str = "DESIGN_DOC"
    classification: str = "INTERNAL"
    updated_at: object = None


@dataclass
class _Packet:
    snippets: list = field(default_factory=list)
    graph: object = None
    provenance: list = field(default_factory=list)


class _FakeLLM:
    configured = True

    def __init__(self, answer):
        self.answer, self.system = answer, None

    async def generate_full(self, system, user, max_tokens=4096):
        from nexus.providers.llm import LLMResult, Usage
        self.system = system
        return LLMResult(text=self.answer, usage=Usage(None, None, None, "fake"))


@pytest.mark.asyncio
async def test_generate_answer_reads_and_removes_the_line_when_asked():
    llm = _FakeLLM("STATUS: not_in_evidence\n제공된 문서에서 해당 정보를 찾을 수 없습니다.")
    res = await generate_answer("질의", _Packet([_Snip()]), llm,  # type: ignore[arg-type]
                                evidence_status_line=True)
    assert res.evidence_status == "not_in_evidence"
    assert not res.answer.startswith("STATUS")
    assert llm.system.endswith(EVIDENCE_STATUS_RULE)


@pytest.mark.asyncio
async def test_without_the_option_nothing_is_parsed_or_asked():
    llm = _FakeLLM("STATUS: answered\n답")
    res = await generate_answer("질의", _Packet([_Snip()]), llm)  # type: ignore[arg-type]
    assert res.evidence_status is None
    assert res.answer == "STATUS: answered\n답"
    assert EVIDENCE_STATUS_RULE not in llm.system


@pytest.mark.asyncio
async def test_code_abstention_reports_no_status():
    res = await generate_answer("질의", _Packet([]), llm_svc=None,  # type: ignore[arg-type]
                                evidence_status_line=True)
    assert res.abstained is True
    assert res.evidence_status is None
