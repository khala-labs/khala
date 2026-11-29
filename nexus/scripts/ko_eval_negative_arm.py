"""답이 없는 음성 실험군을 만드는 규칙 (SPEC-nexus-abstention-gate-negative-arm §2.1).

gold 문서만 빼면 다른 문서가 답을 그대로 담고 있을 수 있다. 2026-11-28 기준선에서 39건 중 16건이
그랬다(`records/audit/2026-11-28-abstention-gate-unit1-baseline.md`). 그 패킷을 `insufficient` 로
불러야 점수가 오르는 실험군은 판정기를 틀린 쪽으로 몬다.

규칙은 **라벨과 패킷만** 본다. 판정이나 답변은 보지 않는다:

1. gold 문서가 패킷에 하나도 없으면 제외한다(`gold_not_in_packet`).
2. 라벨에 `must_contain` 이 없으면 "답이 없다" 를 확인할 수 없으므로 제외한다(`no_must_contain`).
3. gold 문서를 전부 뺀다.
4. 남은 문서 가운데 자기 본문에 `must_contain` 항목이 하나라도 있는 문서를 전부 뺀다.
5. 문서가 하나도 안 남으면 제외한다(`no_document_left`). 빈 패킷은 코드가 이미 기권한다.
6. 직렬화한 패킷(`format_for_llm`) 전체에 `must_contain` 항목이 하나라도 남아 있으면 제외한다
   (`answer_still_in_packet`). 문서 밖(코드 값·그래프·정정 표시)에 답이 남은 경우다.

존재 판정은 채점기의 정본 함수 `facts_present` 를 쓴다. 사본을 두지 않는다.

⚠ **문자열 대조다.** 바꿔 쓴 답은 남는다. 그래서 이 실험군에서 `sufficient` 로 판정되거나 답을
낸 라벨은 id 로 나열되고 분모에 남는다.

⚠ **흔한 말.** `must_contain` 이 흔한 낱말이면 주제 문서를 거의 다 빼서 쉬운 패킷이 된다. gold 가
아닌 문서의 절반 넘게 뺀 라벨은 `common_string` 으로 표시하고, 보고는 그 라벨을 넣은 값과 뺀 값을
함께 낸다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from scripts.ko_eval_answer_quality import facts_present

#: §2.1 최소 크기. 이보다 적으면 실험군은 무효이고 비율을 내지 않는다.
MIN_LABELS = 30

GOLD_NOT_IN_PACKET = "gold_not_in_packet"
NO_MUST_CONTAIN = "no_must_contain"
NO_DOCUMENT_LEFT = "no_document_left"
ANSWER_STILL_IN_PACKET = "answer_still_in_packet"
REASONS = (GOLD_NOT_IN_PACKET, NO_MUST_CONTAIN, NO_DOCUMENT_LEFT, ANSWER_STILL_IN_PACKET)

#: 이 규칙을 실행 파일에 적을 때 쓰는 이름. 규칙을 바꾸면 이름도 바꾼다.
RULE_ID = "negative-arm-2.1"


def doc_key(source_uri: str) -> str:
    """`source_uri` → 라벨의 문서 키. 라벨 게이트·`unreadable_gold` 와 같은 규칙
    (`split_part(source_uri, ':', 2)`)."""
    parts = (source_uri or "").split(":")
    return parts[1] if len(parts) > 1 else ""


def doc_keys(packet) -> list[str]:
    """패킷에 든 문서 키(처음 나온 순서, 중복 없음)."""
    seen: list[str] = []
    for s in packet.snippets:
        k = doc_key(s.source_uri)
        if k not in seen:
            seen.append(k)
    return seen


def doc_text(packet, key: str) -> str:
    """한 문서가 패킷에 실은 본문 전부. 프롬프트에 들어가는 전문(`full_text`)을 쓰고, 비면 `text`."""
    return "\n".join((getattr(s, "full_text", "") or s.text or "")
                     for s in packet.snippets if doc_key(s.source_uri) == key)


def keep_documents(packet, keep: set[str]):
    """``keep`` 에 든 문서만 남긴 **새** 패킷. 원래 패킷은 건드리지 않는다."""
    return replace(
        packet,
        snippets=[s for s in packet.snippets if doc_key(s.source_uri) in keep],
        provenance=[p for p in packet.provenance if doc_key(p.source_uri) in keep],
    )


@dataclass(frozen=True)
class NegativeCase:
    """라벨 하나에 규칙을 적용한 결과. ``packet`` 은 실험군에 들어갈 때만 있다."""

    qid: str
    reason: str | None
    packet: object | None
    documents: int = 0
    dropped_gold: int = 0
    dropped_must_contain: int = 0
    remaining: int = 0
    dropped_snippets: int = 0

    @property
    def included(self) -> bool:
        return self.reason is None

    @property
    def common_string(self) -> bool:
        """gold 가 아닌 문서의 **절반 넘게** `must_contain` 때문에 뺐는가."""
        non_gold = self.documents - self.dropped_gold
        return non_gold > 0 and self.dropped_must_contain * 2 > non_gold

    def counts(self) -> dict:
        return {"documents": self.documents, "dropped_gold": self.dropped_gold,
                "dropped_must_contain": self.dropped_must_contain, "remaining": self.remaining,
                "dropped_snippets": self.dropped_snippets, "common_string": self.common_string}


def build(qid: str, packet, gold: list[str], must_contain: list[list[str]] | None,
          serialise: Callable[[object], str]) -> NegativeCase:
    """§2.1 을 라벨 하나에 적용한다. ``serialise`` 는 답변 경로가 쓰는 직렬화(`format_for_llm`)."""
    keys = doc_keys(packet)
    gold_set = {g for g in (gold or []) if g in keys}
    if not gold_set:
        return NegativeCase(qid, GOLD_NOT_IN_PACKET, None, documents=len(keys))
    if not must_contain:
        return NegativeCase(qid, NO_MUST_CONTAIN, None, documents=len(keys),
                            dropped_gold=len(gold_set))
    non_gold = [k for k in keys if k not in gold_set]
    hit = [k for k in non_gold if any(facts_present(must_contain, doc_text(packet, k)))]
    keep = set(non_gold) - set(hit)
    neg = keep_documents(packet, keep)
    counts = dict(documents=len(keys), dropped_gold=len(gold_set), dropped_must_contain=len(hit),
                  remaining=len(keep), dropped_snippets=len(packet.snippets) - len(neg.snippets))
    if not keep:
        return NegativeCase(qid, NO_DOCUMENT_LEFT, None, **counts)
    if any(facts_present(must_contain, serialise(neg))):
        return NegativeCase(qid, ANSWER_STILL_IN_PACKET, None, **counts)
    return NegativeCase(qid, None, neg, **counts)


def arm_report(cases: list[NegativeCase]) -> dict:
    """실행 파일에 적을 실험군 요약 — id 와 건수만, 라벨 본문은 없다."""
    included = sorted(c.qid for c in cases if c.included)
    return {
        "rule": RULE_ID,
        "min_labels": MIN_LABELS,
        "included": included,
        "valid": len(included) >= MIN_LABELS,
        "excluded": {r: sorted(c.qid for c in cases if c.reason == r) for r in REASONS},
        "common_string": sorted(c.qid for c in cases if c.included and c.common_string),
        "counts": {c.qid: c.counts() for c in cases},
    }
