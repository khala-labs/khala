"""답 형식 프로필의 크기 측정 (SPEC-nexus-answer-format-profile §3.4·§3.7, SPEC-nexus-answer-format-no-shortening).

두 HTTP 답변 경로가 **이 모듈 하나**를 쓴다 — 상한 고르기, 보이는 글자 수, `format` 블록 조립이
표면마다 따로 있으면 하나만 고쳐진다(`packet_for_answer` 와 같은 이유).

⛔ **넘친 답을 줄이지 않는다** (SPEC-nexus-answer-format-no-shortening). 예전에는 두 번째 모델 호출이
남길 단위를 골랐다. 그런데 측정 다섯 번에서 상한을 넘은 답이 2,210건 중 9건뿐이었고, 처음 실제로 돈
7건 가운데 3건은 사람이 읽기에 뜻이 바뀌었다. 1건은 굵게 표시의 짝을 끊어 깨진 `**` 를 사용자에게
보냈다. 지금은 생성한 글을 그대로 내보내고, 넘쳤다는 사실만 `over_cap` 으로 알린다.
`format` 블록의 키는 그대로 둔다 — `shortened` 는 늘 `false`, `shorten_usage` 는 늘 `null` 이다.
"""

from __future__ import annotations

from nexus.llm.prompts import AnswerProfile
from nexus.search.citation_syntax import is_labelled_sources_line
from nexus.search.format_compliance import split_sources, visible_chars

#: `format` 블록의 키. 측정하지 않았을 때도 **키는 그대로** 두고 값을 `None` 으로 둔다.
#: 줄이기를 걷어 낸 뒤에도 응답 계약을 바꾸지 않으려고 `shortened` · `shorten_*` 키를 남긴다.
FORMAT_KEYS = ("profile", "cap", "visible_chars", "visible_chars_before", "over_cap", "shortened",
               "shorten_outcome", "shorten_usage", "sources_line", "profile_text_version")

#: `shorten_outcome` 이 가질 수 있는 값 — 줄이기가 없으므로 상한 안이냐 밖이냐 둘뿐이다.
OUTCOMES = ("not_needed", "still_over")


def has_sources_line(sources: str) -> bool:
    """출처 블록에 접두 인용이 있거나, 라벨 붙은 출처 줄이 있는가.

    라벨 줄은 검증기가 줄마다 전부 확인하므로(`llm/citations.py`), 이 값이 새로 참이 되는 줄은 늘
    검증을 거친 줄이다. 라벨 없는 줄은 예전 그대로 접두 인용 글자만 본다.
    """
    sources = sources or ""
    return "[출처:" in sources or any(is_labelled_sources_line(x) for x in sources.splitlines())


def unmeasured(profile: AnswerProfile) -> dict:
    """기권 · 고정 안내문 · 생성 실패 — 측정할 글이 없다. 키는 남기고 값은 `None`(프로필 이름만)."""
    out = dict.fromkeys(FORMAT_KEYS)
    out["profile"] = profile.name
    return out


def format_report(text: str, profile: AnswerProfile) -> dict:
    """사용자에게 **나간 글**의 `format` 블록. 두 HTTP 경로가 이것만 부른다."""
    body, sources = split_sources(text)
    chars = visible_chars(body)
    over = chars > profile.max_chars
    return {
        "profile": profile.name,
        "cap": profile.max_chars,
        "visible_chars": chars,
        "visible_chars_before": chars,
        "over_cap": over,
        "shortened": False,
        "shorten_outcome": "still_over" if over else "not_needed",
        "shorten_usage": None,
        "sources_line": has_sources_line(sources),
        "profile_text_version": profile.text_version,
    }
