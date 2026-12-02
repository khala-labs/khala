"""답 형식 프로필의 크기 측정과 줄이기 (SPEC-nexus-answer-format-profile §3.4–3.8).

두 HTTP 답변 경로가 **이 모듈 하나**를 쓴다 — 상한 고르기, 보이는 글자 수, `format` 블록 조립이
표면마다 따로 있으면 하나만 고쳐진다(`packet_for_answer` 와 같은 이유).

⛔ **줄이기는 글을 쓰지 않는다.** 모델은 남길 단위 번호만 고르고, 새 본문은 코드가 원문 단위를
원래 순서로 이어 붙여 만든다. 그래서 줄인 답의 인용과 숫자는 원문의 부분집합이다. 줄이기 지시문과
단위 나누기는 `llm/prompts.py` 에 산다(`prompt_version` 이 덮는다).
"""

from __future__ import annotations

import asyncio
import functools
import json
import re
import time
from dataclasses import dataclass

import structlog

from nexus.config import load_config
from nexus.llm.prompts import (
    AnswerProfile,
    build_shorten_prompts,
    locked_units,
    split_units,
    with_intros,
)
from nexus.search.citation_syntax import is_labelled_sources_line
from nexus.search.format_compliance import split_sources, visible_chars

logger = structlog.get_logger()

#: `format` 블록의 키. 측정하지 않았을 때도 **키는 그대로** 두고 값을 `None` 으로 둔다.
FORMAT_KEYS = ("profile", "cap", "visible_chars", "visible_chars_before", "over_cap", "shortened",
               "shorten_outcome", "shorten_usage", "sources_line", "profile_text_version")

#: 줄이기 결과 — 기록과 §6 집계가 같은 낱말을 쓴다.
OUTCOMES = ("not_needed", "shortened", "still_over", "locked_over", "rejected_citation", "failed",
            "disabled")


@dataclass(frozen=True)
class AnswerSettings:
    """운영 스위치 둘. **모델에게 가는 글은 바꾸지 않는다** — 그건 코드(`prompts.py`)에 산다."""
    shorten_enabled: bool = True
    shorten_timeout_s: float = 20.0


@functools.lru_cache(maxsize=1)
def answer_settings() -> AnswerSettings:
    """config 의 `answer:` 절을 **한 번** 읽는다. 요청마다 읽으면 검증한 값과 쓴 값이 갈릴 수 있다."""
    raw = (load_config() or {}).get("answer") or {}
    enabled = raw.get("shorten_enabled", True)
    timeout = raw.get("shorten_timeout_s", 20)
    if not isinstance(enabled, bool):
        raise ValueError("answer.shorten_enabled 는 true/false 여야 한다")
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ValueError("answer.shorten_timeout_s 는 양수여야 한다")
    return AnswerSettings(enabled, float(timeout))


def has_sources_line(sources: str) -> bool:
    """출처 블록에 접두 인용이 있거나, 라벨 붙은 출처 줄이 있는가.

    라벨 줄은 검증기가 줄마다 전부 확인하므로(`llm/citations.py`), 이 값이 새로 참이 되는 줄은 늘
    검증을 거친 줄이다. 라벨 없는 줄은 예전 그대로 접두 인용 글자만 본다.
    """
    sources = sources or ""
    return "[출처:" in sources or any(is_labelled_sources_line(x) for x in sources.splitlines())


def unmeasured(profile: AnswerProfile) -> dict:
    """기권 · 고정 안내문 · 생성 실패 — 잴 것이 없다. 키는 남기고 값은 `None`(프로필 이름만)."""
    out = dict.fromkeys(FORMAT_KEYS)
    out["profile"] = profile.name
    return out


def format_report(text: str, profile: AnswerProfile, *, before: int | None = None,
                  shortened: bool = False, outcome: str | None = None,
                  shorten_usage: dict | None = None) -> dict:
    """사용자에게 **나간 글**의 `format` 블록. 두 HTTP 경로가 이것만 부른다."""
    body, sources = split_sources(text)
    chars = visible_chars(body)
    return {
        "profile": profile.name,
        "cap": profile.max_chars,
        "visible_chars": chars,
        "visible_chars_before": chars if before is None else before,
        "over_cap": chars > profile.max_chars,
        "shortened": shortened,
        "shorten_outcome": outcome if outcome is not None else
        ("not_needed" if chars <= profile.max_chars else "still_over"),
        "shorten_usage": shorten_usage,
        "sources_line": has_sources_line(sources),
        "profile_text_version": profile.text_version,
    }


_KEEP_JSON = re.compile(r"\{.*\}", re.S)


def parse_keep(raw: str, n_units: int) -> set[int] | None:
    """모델 출력 → 남길 단위 번호(0부터). 형식이 틀리면 None — 그때는 원문을 돌려준다."""
    m = _KEEP_JSON.search(raw or "")
    if not m:
        return None
    try:
        keep = json.loads(m.group(0)).get("keep")
    except (ValueError, AttributeError):
        return None
    if not isinstance(keep, list) or not keep:
        return None
    out: set[int] = set()
    for k in keep:
        if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= n_units:
            return None
        out.add(k - 1)
    return out


@dataclass
class ShortenResult:
    text: str
    outcome: str
    usage: dict | None = None
    ms: int | None = None


def _inline_verified(text: str, packet) -> set[tuple[str, str]]:
    from nexus.llm.citations import validate_citations
    return {(c.title, c.section) for c in validate_citations(text, packet).citations if c.verified}


def _full_report_kept(original: str, final: str, packet) -> bool:
    """줄인 전체 글의 인용 보고가 원문과 같은가 — 검증된 (제목, 섹션) 집합이 같고, 미검증 제목은 줄기만 한다."""
    from nexus.llm.citations import validate_citations
    a, b = validate_citations(original, packet), validate_citations(final, packet)
    va = {(c.title, c.section) for c in a.citations if c.verified}
    vb = {(c.title, c.section) for c in b.citations if c.verified}
    ua = {c.title for c in a.citations if not c.verified}
    ub = {c.title for c in b.citations if not c.verified}
    return va == vb and ub <= ua


async def shorten(text: str, profile: AnswerProfile, llm_svc, packet, *, weak_evidence: bool,
                  settings: AnswerSettings | None = None) -> ShortenResult:
    """본문이 상한을 넘으면 **삭제만으로** 줄인다. 못 줄이면 원문과 그 이유를 돌려준다.

    줄이기 실패는 `llm_failed` 가 아니다 — 답은 이미 있고, 크기만 못 맞췄다.
    """
    settings = settings or answer_settings()
    body, sources = split_sources(text)
    if visible_chars(body) <= profile.max_chars:
        return ShortenResult(text, "not_needed")
    if not settings.shorten_enabled:
        return ShortenResult(text, "disabled")
    units = split_units(body)
    locked = locked_units(units, weak_evidence)
    # 잠긴 단위만으로도 넘치면 모델을 부를 까닭이 없다.
    if visible_chars("".join(units[i].text for i in sorted(with_intros(units, locked)))) > profile.max_chars:
        return ShortenResult(text, "locked_over")
    system, user = build_shorten_prompts(units, profile.max_chars)
    start = time.time()
    usage: dict | None = None
    try:
        r = await asyncio.wait_for(llm_svc.generate_full(system, user),
                                   timeout=settings.shorten_timeout_s)
        u = r.usage
        usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                 "cost_usd": u.cost_usd, "model": u.model}
        picked = parse_keep(r.text, len(units))
    except Exception as e:  # noqa: BLE001 — 시간 초과·공급자 오류 모두 "원문을 돌려준다" 한 갈래
        logger.warning("answer_shorten_failed", error=str(e))
        return ShortenResult(text, "failed", usage, int((time.time() - start) * 1000))
    ms = int((time.time() - start) * 1000)
    if picked is None:
        return ShortenResult(text, "failed", usage, ms)
    keep = with_intros(units, picked | locked)
    new_body = "".join(units[i].text for i in sorted(keep))
    new_text = new_body + sources
    # 출처 블록은 그대로 다시 붙으므로 잃을 수 없다. 본문의 인라인 인용은 잃을 수 있다 —
    # 검증된 인라인 인용이 빠졌는데 그 문서가 출처 블록에도 없으면 기각한다.
    lost = _inline_verified(body, packet) - _inline_verified(new_body, packet)
    in_block = _inline_verified(sources, packet)
    if lost - in_block:
        return ShortenResult(text, "rejected_citation", usage, ms)
    # 전체 글로 한 번 더 — 블록을 그대로 다시 붙여도, 앞쪽의 닫는 괄호가 지워지면 검증기가 블록의
    # 인용에 닿지 못하거나 미검증 제목이 바뀐다. 닫히지 않은 괄호 뒤가 풀려 인용이 **새로 생길** 수도
    # 있다. 프로필 SPEC §3.5 의 "줄인 답의 인용은 원문의 부분집합" 을 여기서 지킨다
    # (SPEC-nexus-citation-shape-tolerance §3.5).
    if not _full_report_kept(text, new_text, packet):
        return ShortenResult(text, "rejected_citation", usage, ms)
    if visible_chars(new_body) > profile.max_chars:
        return ShortenResult(text, "locked_over" if keep - picked else "still_over", usage, ms)
    return ShortenResult(new_text, "shortened", usage, ms)
