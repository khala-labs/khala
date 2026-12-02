"""인용 문법 — `[출처: …]` 의 여는 표기와, 답변 근거 본문 안에서 그 문법을 벗기는 함수.

⛔ **왜 따로 있나 (2026-11-12 구조 점검).** `as_quoted_content` 는 `llm/citations.py` 에 있었고,
근거 묶음을 글로 바꾸는 `search/evidence_packet.py` 가 그것을 가져갔다. 그런데 `llm/answer.py` 는
`search` 의 여러 모듈을 가져오므로 `llm` 과 `search` 가 서로를 import 하는 순환이 생겼다. 문법
자체는 어느 쪽 것도 아니라 여기 둔다: `search` 가 쓰고, 인용 검증기(`llm/citations.py`)는 같은
여는 표기를 여기서 가져간다.
"""

from __future__ import annotations

import re

#: 인용 문법의 여는 표기. 검증기와 벗기기가 같은 값을 쓴다.
CITATION_OPEN = "[출처:"


#: 답변 근거 본문 안의 인용 표기를 **내용으로** 바꾼 모양. 인용 문법이 아니어야 한다.
QUOTED_PREFIX = "(그 문서가 댄 근거: "


def as_quoted_content(text: str) -> str:
    """답변 근거 본문 안의 `[출처: …]` 를 **인용이 아닌 내용**으로 바꾼다.

    ⛔ **왜 필요한가 (실측 2026-09-23).** 설명 레이어의 LLM 설명이 코퍼스에 들어오면서, 그
    본문에 `[출처: 인터페이스 계약 명세서 …]` 가 **글자로** 들어 있게 됐다. 답이 그것을
    **제 인용으로 옮겨 적었다** — 그 문서는 근거 묶음에 없었다. 지난 답의 인용이 새 답의
    인용으로 승격되는 것이고, **한 세대에 한 번씩 근거 없이 신뢰가 오른다.**

    등급 주석에 *"이 문서 안에 적힌 인용은 이 문서의 내용이지 네 근거가 아니다"* 를 넣어
    막았는데, **넷 중 하나에서 다시 났다.** 프롬프트만이 지키는 약속은 확률이다.

    ⭐ **그리고 이 자리는 애초에 우리가 만든 것이다.** 우리가 **인용 문법 그대로인 문자열**을
    모델에게 먹이고, 같은 문법으로 인용을 쓰라고 시킨다. 베끼는 것이 이상한 일이 아니다.
    ⇒ 주석이 *"이것은 내용이다"* 라고 **말하는** 대신, 근거 묶음이 그것을 **내용으로 보여 준다.**

    ⚠ **지우지 않는다.** 그 설명이 무엇을 근거로 댔는지는 **그 문서의 내용**이고, 지우면
    읽는 쪽이 그 사실을 잃는다. 문법만 벗긴다.

    ⚠ 제목에 대괄호가 들어갈 수 있으므로 `llm/citations.py::_inner_citations` 와 **같은 깊이 세기**를 쓴다 —
    정규식으로 첫 `]` 에서 끊으면 `[파티룸] 디제잉 정책` 같은 제목이 잘린다(2026-08-08).
    """
    out, i = [], 0
    while (start := text.find(CITATION_OPEN, i)) != -1:
        depth, j = 1, start + len(CITATION_OPEN)
        while j < len(text) and depth:
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
            j += 1
        if depth:                      # 안 닫혔다 — 남은 것은 그대로 둔다
            break
        out.append(text[i:start])
        out.append(QUOTED_PREFIX + text[start + len(CITATION_OPEN):j - 1].strip() + ")")
        i = j
    out.append(text[i:])
    return "".join(out)


def bracket_spans(text: str, start_at: int = 0) -> list[tuple[int, int]]:
    """짝이 맞는 대괄호 구간 `[a, b)` 목록 — 최상위만(안쪽 중첩은 안 낸다).

    **제목에 대괄호가 들어갈 수 있어** 깊이를 센다(`[출처: [파티룸] 디제잉 정책, 역할 표]`).
    닫히지 않은 대괄호는 무시한다. 깨진 인용에 크래시하지 않는다. 인용 검증기(`llm/citations.py`)와
    답 모양 측정(`search/format_compliance.py`)이 이 하나를 쓴다.
    """
    out: list[tuple[int, int]] = []
    i = start_at
    while (start := text.find("[", i)) != -1:
        depth, j = 1, start + 1
        while j < len(text) and depth:
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
            j += 1
        if depth:
            break
        out.append((start, j))
        i = j
    return out


# ── 라벨 붙은 출처 줄 (SPEC-nexus-citation-shape-tolerance §3.2) ───────────────────────────

#: 출처 줄 앞의 라벨 — `출처:`, `**출처:**`, `**출처**:`. 마크업을 벗긴 뒤 본다. 출처 블록 판정
#: (`search/format_compliance.py`)과 인용 검증기(`llm/citations.py`)가 이 하나를 쓴다.
SOURCES_LABEL = re.compile(r"^(?:출처|참고|Sources?)\s*:\s*")
#: 목록 머리 하나 — `- `, `* `, `1. `.
LIST_HEAD = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+")
_SEPARATORS = re.compile(r"[\s,·;]*")


def normalised_sources_line(line: str) -> str:
    """출처 줄 판정용 글 — 다듬고, 목록 머리 하나와 강조(`**` `__`)를 벗기고, 다시 다듬는다."""
    body = LIST_HEAD.sub("", line.strip())
    return body.replace("**", "").replace("__", "").strip()


def is_citation_span(text: str, a: int, b: int) -> bool:
    """`bracket_spans` 가 낸 구간 하나가 인용 구간인가. 빈 괄호와 마크다운 링크 `[…](…)` 는 아니다."""
    return bool(text[a + 1:b - 1].strip()) and text[b:b + 1] != "("


def is_labelled_sources_line(line: str) -> bool:
    """라벨 + 대괄호 구간뿐인 줄인가 (§3.2).

    ⛔ **왜 라벨이 필요한가.** 라벨 없는 맨 대괄호 줄은 체크박스·각주·선택지일 수 있다. 라벨이 그
    괄호들을 인용이라고 **말한다** — 그래서 이 줄에서만 해소 실패를 미검증으로 센다(`llm/citations.py`).
    ⚠ 라벨 뒤에 다른 글이 하나라도 있으면 이 줄이 아니다(`참고: 이 값은 [선택] 사항입니다`).
    """
    body = normalised_sources_line(line)
    m = SOURCES_LABEL.match(body)
    if not m:
        return False
    rest = body[m.end():]
    spans = bracket_spans(rest)
    if not spans:
        return False
    gaps, last = [], 0
    for a, b in spans:
        if not is_citation_span(rest, a, b):
            return False
        gaps.append(rest[last:a])
        last = b
    gaps.append(rest[last:])
    return _SEPARATORS.fullmatch("".join(gaps)) is not None
