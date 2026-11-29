"""답변 첫 줄의 상태 줄을 읽는다 (SPEC-nexus-answer-evidence-status §2.1 · §4.2).

답변 LLM 은 근거에 답이 없으면 글로 그렇게 말한다(2026-11-29 측정, 답이 없는 패킷 198건 모두).
그 사실은 글 안에만 있어서 기계가 못 읽었고, 글에 문자열 규칙을 거는 방법은 측정에서 실패했다
(`refuses` 는 정상 답 39건 중 32–39건에서 켜졌다). 그래서 답변 LLM 에게 첫 줄에 상태를 한 줄로
쓰게 하고, 코드는 그 한 줄만 정확히 대조해 읽는다.

⚠ **이 값은 답변 LLM 의 자기 보고다.** 판정이 아니다. 어떤 코드도 이 값으로 답을 막거나 바꾸지
않는다 — 지우는 것은 상태 줄 자체뿐이다.

규칙:

- 상태 줄은 답의 **첫 번째 비어 있지 않은 줄**이다.
- 정확히 `STATUS: answered` · `STATUS: partial` · `STATUS: not_in_evidence` 중 하나여야 한다.
  ASCII, 대소문자 구분, 앞뒤 공백만 허용, 마크다운 없음.
- 그 밖의 모든 것은 `unparseable` 이고, 글은 **한 글자도 바꾸지 않고** 돌려준다.
- 스트림은 첫 줄이 끝날 때까지 글을 붙잡는다. 처음 80자 안에 줄바꿈이 없으면 붙잡은 글을 그대로
  흘려보내고 `unparseable` 이다.

JSON 경로(`parse`)와 스트림 경로(`StreamSplitter`)는 **같은 판정 함수**(`_judge_first_line`)를
쓴다. 두 경로가 같은 출력에 같은 결과를 내는지는 `tests/test_evidence_status.py` 가 조각 단위로
검사한다.
"""

from __future__ import annotations

import re

ANSWERED, PARTIAL, NOT_IN_EVIDENCE, UNPARSEABLE = (
    "answered", "partial", "not_in_evidence", "unparseable")
VALUES = (ANSWERED, PARTIAL, NOT_IN_EVIDENCE)

#: 스트림이 첫 줄을 기다리는 최대 글자 수. 상태 줄은 가장 긴 것도 24자다.
HOLD_BUDGET = 80

_LINE = re.compile(r"[ \t]*STATUS: (answered|partial|not_in_evidence)[ \t]*")


def _judge_first_line(head: str) -> str | None:
    """첫 줄 후보(줄바꿈 앞까지의 글) 하나를 판정한다. 맞으면 값, 아니면 None."""
    m = _LINE.fullmatch(head.rstrip("\r"))
    return m.group(1) if m else None


def _split_first_line(text: str) -> tuple[str, str, str] | None:
    """(앞의 빈 줄들, 첫 비어 있지 않은 줄, 나머지). 첫 줄이 아직 안 끝났으면 None."""
    i = 0
    while True:
        j = text.find("\n", i)
        if j < 0:
            return None
        line = text[i:j]
        if line.strip():
            return text[:i], line, text[j + 1:]
        i = j + 1


def parse(text: str, budget: int = HOLD_BUDGET) -> tuple[str, str]:
    """(상태, 독자에게 보일 글). 상태 줄을 못 읽으면 (`unparseable`, 원문 그대로).

    ``budget`` 은 스트림과 같은 한도다 — 첫 줄이 그보다 늦게 끝나면 스트림은 이미 흘려보냈으므로,
    여기서도 `unparseable` 이어야 두 경로가 같은 답을 낸다.
    """
    text = text or ""
    split = _split_first_line(text)
    if split is None:
        # 줄바꿈이 없는 답 — 한 줄짜리 답 전체가 상태 줄일 때만 읽는다.
        value = _judge_first_line(text) if text.strip() and len(text) <= budget else None
        return (value, "") if value else (UNPARSEABLE, text)
    blank, line, rest = split
    if len(blank) + len(line) > budget:
        return UNPARSEABLE, text
    value = _judge_first_line(line)
    if value is None:
        return UNPARSEABLE, text
    return value, rest


class StreamSplitter:
    """조각으로 오는 답에서 상태 줄을 떼어 낸다. `feed` 가 내보낼 글을 돌려주고, `finish` 가 남은 글을.

    상태는 `status` 에 있다 — 판정 전에는 None.
    """

    def __init__(self, budget: int = HOLD_BUDGET) -> None:
        self.budget = budget
        self.status: str | None = None
        self._held = ""

    def feed(self, chunk: str) -> str:
        if self.status is not None:
            return chunk
        self._held += chunk
        split = _split_first_line(self._held)
        if split is None:
            if len(self._held) > self.budget:
                return self._release(UNPARSEABLE)
            return ""
        blank, line, rest = split
        value = _judge_first_line(line) if len(blank) + len(line) <= self.budget else None
        if value is None:
            return self._release(UNPARSEABLE)
        self.status, self._held = value, ""
        return rest

    def finish(self) -> str:
        """스트림 끝. 아직 판정 전이면 `parse` 와 같은 규칙으로 마무리한다."""
        if self.status is not None:
            return ""
        value, shown = parse(self._held)
        self.status, self._held = value, ""
        return shown

    def _release(self, status: str) -> str:
        self.status, held, self._held = status, self._held, ""
        return held
