"""LLMService 호출 + 답변 근거 기반 답변 생성.

Evidence packet을 LLM에 전달하여 답변 근거 기반 답변을 생성한다.
LLM 실패 시에도 evidence snippet은 그대로 제공한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import structlog

from nexus.documents.staleness import annotate_staleness
from nexus.llm.failure import classify as classify_failure
from nexus.llm.citations import validate_citations
from nexus.llm.numbers import number_items, validate_numbers
from nexus.labels import SYNTHETIC_LABEL
from nexus.llm.prompts import AnswerProfile, build_prompts, effective_context
from nexus.search.format_compliance import shape_if_measured
from nexus.llm.answer_format import format_report, unmeasured as unmeasured_format
from nexus.providers.llm import LLMService
from nexus.search.anchor_status import summarize
from nexus.search.provenance import mark as tier_mark
from nexus.search.doc_debt import summarize as summarize_debt
from nexus.search.evidence_packet import EvidencePacket, format_for_llm

if TYPE_CHECKING:  # 런타임 import 불필요(순환 회피) — 타입 힌트만 쓴다
    from nexus.search.spans import SpanSet

logger = structlog.get_logger(__name__)


def _load_staleness_ttl() -> dict:
    """config.yaml 의 staleness.ttl_days. 부재/오류 시 {} + 경고 로그(조용한 비활성 방지)."""
    try:
        import yaml
        from pathlib import Path

        cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8")) or {}
        ttl = (cfg.get("staleness") or {}).get("ttl_days")
        if isinstance(ttl, dict):
            return ttl
        logger.warning("staleness_ttl_missing", detail="staleness.ttl_days 부재 — 신선도 판정 비활성")
        return {}
    except Exception as e:
        logger.warning("staleness_ttl_load_failed", error=str(e))
        return {}


@dataclass
class AnswerResult:
    """답변 결과."""
    answer: str = ""
    evidence_snippets: list[dict] = field(default_factory=list)
    #: 답변 근거 문서에 붙은 결정론적 부채(supersede·제목 중복). 없으면 None.
    doc_debts: list[dict] | None = None
    graph_findings: dict | None = None
    provenance: list[dict] = field(default_factory=list)
    route_used: str = ""
    timing_ms: dict = field(default_factory=dict)
    llm_failed: bool = False
    #: **왜** 실패했는가 (`nexus.llm.failure` 의 안정 코드) — 실패했을 때만 채워진다.
    #: 불리언 하나만으로는 "기다리면 되는 실패" 와 "사람이 결제해야 하는 실패" 가 구별되지
    #: 않고, 2026-08-13 슬랙 파일럿에서 크레딧 소진에 대고 "잠시 후 다시 시도" 라고 답했다.
    llm_failure_reason: str | None = None
    # 인용 사후검증(SPEC-nexus-citation-validation): 각 [출처: …] 가 답변 근거 packet 에 실재하는가.
    citations: list[dict] = field(default_factory=list)
    unverified_citations: int = 0
    # 숫자 근거검증(SPEC-nexus-answer-number-verification): 답변의 유의미 숫자가 답변 근거+질의에 실재하는가.
    numbers: list[dict] = field(default_factory=list)
    unverified_numbers: int = 0
    # LLM 토큰/비용(SPEC-nexus-llm-usage-capture): {input_tokens, output_tokens, cost_usd, model,
    # provider, served_model} | None. 마지막 둘은 SPEC-nexus-llm-call-record §3.3. 답변 호출이
    # 끝나지 않았으면 None 그대로다 — 실패한 호출의 백엔드는 응답이 아니라 기록(search_log)에 있다.
    usage: dict | None = None
    #: 답변 호출을 **시도한** 서비스 (SPEC-nexus-llm-call-record §3.3). 호출 전에 채운다 — 실패한
    #: 호출은 `Usage` 를 돌려주지 않으므로 거기서 읽을 수 없다. 시도하지 않았으면 None.
    llm_provider: str | None = None
    llm_model: str | None = None
    #: 답변 호출이 돌려준 `Usage` 그대로 (응답이 밝힌 모델·본 모델 수). 응답에는 싣지 않는다.
    llm_usage: object | None = None
    # 근거 신선도(SPEC-nexus-answer-staleness-warning): TTL 초과 근거 개수. 스니펫별 staleness 는 evidence_snippets 에.
    n_stale: int = 0
    # 기권 — **코드가 내리는 판단**이지 답변 문장에서 읽어내는 것이 아니다.
    #
    # 기권은 이미 있었다: 답변 근거가 하나도 없으면 LLM 을 부르지 않고 정해진 문장을 돌려준다. 그런데
    # 그 사실이 **문장 안에만** 있어서 기계가 읽을 수 없었다 — 한국어 문자열 대조 말고는. 그래서
    # 평가 라벨의 '답변불가' 5건이 어느 집계에도 안 들어갔다(KOREAN_SEARCH_QUALITY.md §2.3:
    # "Nexus 에 기권 기제가 없어 측정할 것이 없다").
    #
    # **여기서 새 임계값을 만들지 않는다.** "점수가 낮으면 기권" 같은 규칙은 측정해 보지 않은 숫자를
    # 게이트로 굳히는 짓이고, 이 리포는 그 실수를 오늘 세 번 했다. 드러내는 것은 이미 코드가
    # 내리고 있던 판단 하나뿐이다.
    abstained: bool = False
    abstain_reason: str = ""        # "" | "no_evidence"
    #: 답변 근거는 있었지만 **잘 맞지 않았다**. 기권이 아니다 — 답은 나가되 짧게 물러난다.
    #: API 표면이 사용자에게 알릴 수 있도록 결과에 남긴다(`search/confidence.py`).
    weak_evidence: bool = False
    #: 이 답의 근거 묶음과 프롬프트를 만든 **코드의 버전** (`llm/prompt_version.py`). 근거 묶음에 찍힌
    #: 값을 옮긴다 — 여기서 다시 세면 응답과 기록이 갈릴 수 있다. 기권해도 조립은 돌았으므로 실린다.
    prompt_version: str = ""
    #: 코퍼스의 버전과 검색 핑거프린트 (`search/versions.py`). 같은 이유로 근거 묶음에서 옮긴다.
    corpus_version: str = ""
    search_fingerprint: str = ""
    #: 답 형식 프로필의 측정(SPEC-nexus-answer-format-profile §3.7). 프로필이 없으면 None —
    #: 응답에서 키 자체가 빠진다. 기권·실패면 키는 있고 값은 `None`(측정 안 함).
    #: 넘친 답은 줄이지 않는다(SPEC-nexus-answer-format-no-shortening) — `over_cap` 으로만 알린다.
    format: dict | None = None


@dataclass
class EvidenceView:
    """답변 근거를 **응답 모양으로** 바꾼 것 — 두 HTTP 답변 경로가 같은 함수로 만든다.

    ⛔ **왜 (SPEC-nexus-shared-answer-pipeline §4.3).** 스트림이 이 변환을 `api.py` 안에 따로
    갖고 있었고, 두 사본이 갈렸다: 출처 항목은 한쪽이 `approved_hash`, 다른 쪽이 `doc_title`
    을 냈고, 관측 간선의 호출 수는 `calls` 와 `call_count` 로 이름이 달랐으며, 합성 자료 표시는
    한동안 스트림에서만 빠졌다. 이제 사본이 없다. 갈렸던 키는 **둘 다** 싣는다 — 어느 소비자도
    읽던 키를 잃지 않는다(웹 클라이언트는 `call_count` 를 읽는다).
    """

    snippets: list[dict]
    n_stale: int
    graph_findings: dict | None
    provenance: list[dict]


def abstention(packet: EvidencePacket) -> tuple[bool, str]:
    """기권 판정 — 답변 근거가 0건이면 기권한다. 두 HTTP 답변 경로가 같은 함수로 정한다."""
    return (True, "no_evidence") if not packet.snippets else (False, "")


def evidence_view(packet: EvidencePacket) -> EvidenceView:
    """답변 근거 스니펫 · 그래프 소견 · 출처 목록. 순위(`_ranked`)는 히트를 가진 호출자가 단다."""
    # Evidence snippets 변환 (updated_at 은 신선도 판정용 datetime 으로 넣었다가 아래서 판정 후 ISO 직렬화)
    snippets = [
        {
            "chunk_rid": s.chunk_rid,
            "doc_title": s.doc_title,
            "section_path": s.section_path,
            "source_uri": s.source_uri,
            "text": s.text,
            "score": s.score,
            "doc_type": s.doc_type,  # 차원-A 타입(S3) — 웹 클라이언트 타입 배지용
            # 등급은 응답까지 간다 (ADR-0010 hop 5) — 배지를 달 수 있어야 한다.
            "provenance_tier": getattr(s, "provenance_tier", "authored"),
            # API 표면 둘이 같은 사실을 낸다 (api.py 의 같은 자리 주석 참조).
            "provenance_mark": tier_mark(getattr(s, "provenance_tier", "authored")),
            # 이 문단이 부른 코드 이름의 현재 상태. 앵커가 없으면 `None` 이고, 그때 응답은
            # 오늘과 같은 모양이다. 표현계층이 셈을 다시 하지 않도록 **여기서 요약해** 보낸다.
            "code_anchors": summarize(getattr(s, "code_anchors", []),
                                      getattr(s, "code_deleted", []),
                                      getattr(s, "code_scan", None)),
            # CRM 마커(`nexus/labels.py`) — 등급과 같은 자리, 같은 이유로 응답까지 간다.
            # 합성 자료임을 답변 근거 옆에 못 달면, 지어낸 절차가 실제 운영 문서와 같은 얼굴로
            # 인용된다. 검색이 잘될수록 나쁜 종류의 결함이다.
            "labels": list(getattr(s, "labels", ()) or ()),
            "synthetic": SYNTHETIC_LABEL in (getattr(s, "labels", ()) or ()),
            "updated_at": s.updated_at,
        }
        for s in packet.snippets
    ]
    # 답변 근거 신선도 판정(결정론적) — TTL 초과 답변 근거를 스니펫별 staleness + 답변레벨 n_stale 로.
    snippets, n_stale = annotate_staleness(
        snippets, datetime.now(timezone.utc), _load_staleness_ttl())
    for sn in snippets:                      # datetime → ISO 문자열(응답 직렬화용)
        _ua = sn.get("updated_at")
        sn["updated_at"] = _ua.isoformat() if _ua else None

    # Graph findings 변환 (diff_flags 포함)
    graph_findings = None
    if packet.graph:
        graph_findings = {
            "center": packet.graph.center_name,
            "designed_edges": [
                {"type": e.edge_type, "from": e.from_name, "to": e.to_name,
                 "confidence": e.confidence, "source_category": e.source_category}
                for e in packet.graph.edges
            ],
            "observed_edges": [
                {"type": o.edge_type, "from": o.from_name, "to": o.to_name,
                 "calls": o.call_count, "call_count": o.call_count,
                 "error_rate": o.error_rate,
                 "latency_p95": o.latency_p95, "trace_query_ref": o.trace_query_ref}
                for o in packet.graph.observed_edges
            ],
        }

    # Provenance (source_version 포함)
    provenance = [
        {
            "doc_rid": p.doc_rid,
            "source_uri": p.source_uri,
            "source_version": p.source_version,
            "approved_hash": p.approved_hash,
            "doc_title": p.doc_title,
        }
        for p in packet.provenance
    ]
    return EvidenceView(snippets=snippets, n_stale=n_stale,
                        graph_findings=graph_findings, provenance=provenance)


def _shown_query(query: str, user_query: str | None) -> str:
    """모델이 **질의 자리에서 실제로 본** 텍스트. 숫자 근거검증의 대조 대상이다.

    검증기는 "LLM 이 본 것에 있는가" 를 묻는다(`nexus/llm/numbers.py`). U2 로 원문이 프롬프트에
    들어갔는데 이 대조 대상이 재작성 질의뿐이면, **사용자가 직접 쓴 숫자**("상위 25개만")를
    답변이 되풀이했다는 이유로 무근거 배지가 뜬다. 그것은 검증기의 완화가 아니라 사실 반영이다.
    """
    if user_query is None or user_query == query:
        return query
    return f"{query}\n{user_query}"


def _verify(result: AnswerResult, packet, evidence_text: str, query: str,
            user_query: str | None, answer_context: str | None) -> None:
    """인용·숫자 검증을 `result.answer` 에 대해 한다. 줄인 답에도 같은 함수가 다시 돈다."""
    # 인용 검증 — LLM 이 준 답을 packet 과 대조(코드가 판정, LLM 을 신뢰하지 않음).
    report = validate_citations(result.answer, packet)
    result.citations = [
        {"title": c.title, "section": c.section, "verified": c.verified,
         "provenance_tier": getattr(c, "provenance_tier", "authored"),
         # ⛔ **등급만 주면 소비자가 문자열을 지어낸다** (실측 2026-09-23). 답변 근거 스니펫은
         #    위에서 `provenance_mark` 를 받는데 인용은 등급 값만 받고 있었다 — 그런데
         #    **읽는 사람이 보는 것은 인용 목록**이다.
         #
         #    `provenance.py` 머리말이 그 자리를 이미 적어 뒀다: *"각자 문자열을 지어내면
         #    API 표면마다 다른 말을 하게 되고, 그러면 등급은 API 표면마다 다른 뜻이 된다."*
         #
         # ⚠ **이제 더 문다.** 첫 운영자 질의에서는 모델이 산문에 *"이 설명들은 이전 LLM
         #    판정이 만든 것"* 이라고 **스스로** 적었는데, 재확인 버전에서는 안 적었다.
         #    산문은 버전마다 흔들린다 — 그것이 유일한 신호면 신호가 아니다.
         #    ⇒ **결정성으로 나가는 쪽을 완성한다** (핵심 원칙 2: 시스템이 정하고 LLM 은
         #    서술한다). 모델이 말하기를 바라는 대신 시스템이 말한다.
         "provenance_mark": tier_mark(getattr(c, "provenance_tier", "authored"))}
        for c in report.citations
    ]
    result.unverified_citations = report.unverified_count
    # 숫자 근거검증 — 답변의 유의미 숫자가 LLM 이 본 것(evidence_text + query + 자료)에 실재하는가.
    nreport = validate_numbers(result.answer, evidence_text, _shown_query(query, user_query),
                               context=effective_context(answer_context) or "")
    result.numbers = number_items(nreport)
    result.unverified_numbers = nreport.unverified_count


async def generate_answer(
    query: str,
    packet: EvidencePacket,
    llm_svc: LLMService,
    route_used: str = "",
    timing_ms: dict | None = None,
    user_query: str | None = None,
    confidence=None,
    spans: "SpanSet | None" = None,
    answer_context: str | None = None,
    narrate: bool = True,
    *,
    profile: AnswerProfile | None,
) -> AnswerResult:
    """답변 근거 기반 답변 생성.

    Args:
        query: 검색에 사용한 질의 — 멀티턴에서는 재작성된 문장이다
        packet: Evidence packet (snippets + graph + provenance)
        llm_svc: LLMService 인스턴스
        route_used: 사용된 검색 경로
        timing_ms: 검색 타이밍 정보
        user_query: 사용자가 **실제로 친 문장**(`req.query` 그대로). `query` 와 같거나 None 이면
            프롬프트는 오늘과 바이트 단위로 같다 (SPEC-nexus-multi-turn-narration §4 I1·I3).
        confidence: `SearchResult.confidence`. 약하면 **응답 계약**이 바뀐다 — 짧게, 범위 밖임을
            먼저. 안 주거나 약하지 않으면 프롬프트는 오늘과 바이트 단위로 같다.
        spans: `SearchResult.spans` (SPEC-nexus-stage-spans). None 이면(기본, 캡처 꺼짐)
            answer span 을 안 남긴다.
        answer_context: 요청자가 준 자료(`AnswerRequest.answer_context`). **답변 프롬프트에만**
            들어가고 검색에는 안 닿는다. 없으면 프롬프트는 오늘과 바이트 단위로 같다.
        narrate: False 면 **근거까지만** 만들고 모델을 안 부른다(`evidence_only` 요청).
            근거 필드는 생성하는 버전과 같은 코드가 만든다 — 그래서 이 함수 안에서 갈린다.
        profile: 답 형식 프로필(SPEC-nexus-answer-format-profile). **기본값이 없다** — 빠뜨린
            호출부는 TypeError 로 드러난다. 없으면 `profile=None` 을 명시한다. 근거만 받는 요청에서는
            쓰이지 않는다(`answer_context` 와 같은 규칙).

    Returns:
        AnswerResult
    """
    result = AnswerResult(
        route_used=route_used,
        timing_ms=timing_ms or {},
        prompt_version=getattr(packet, "prompt_version", "") or "",
        corpus_version=getattr(packet, "corpus_version", "") or "",
        search_fingerprint=getattr(packet, "search_fingerprint", "") or "",
    )

    view = evidence_view(packet)
    result.evidence_snippets, result.n_stale = view.snippets, view.n_stale
    result.graph_findings, result.provenance = view.graph_findings, view.provenance

    # 답변 근거 문서 부채 — 계산은 하지만 아직 어느 API 표면도 내보내지 않는다
    # (SPEC-nexus-shared-answer-pipeline §8 의 열린 질문).
    result.doc_debts = summarize_debt(getattr(packet, "debts", []))

    if not narrate:
        # ── 여기까지가 검색 근거다. 생성하는 버전과 **같은 코드**가 만들었다 ──
        # 적합도는 검색의 사실이라 그대로 낸다(아래 생성 버전과 같은 규칙). 안 돈 생성 단계도
        # 남긴다 — 「꺼져 있었다」와 「돌았는데 0」은 다른 사실이다(`fired`).
        result.weak_evidence = bool(packet.snippets and confidence is not None
                                    and confidence.weak)
        if spans is not None:
            spans.add_answer(n_in=len(packet.snippets), fired=False)
        return result

    # LLM 호출
    if not packet.snippets:
        result.answer = "제공된 문서에서 해당 정보를 찾을 수 없습니다."
        result.abstained, result.abstain_reason = abstention(packet)
        if profile is not None:
            result.format = unmeasured_format(profile)
        if spans is not None:
            # 모양은 **답변일 때만** 잰다 — 여기 문자열은 고정 안내문이라 세면 상수를 센다.
            spans.add_answer(
                n_in=len(packet.snippets), n_citations=len(result.citations),
                unverified_citations=result.unverified_citations,
                unverified_numbers=result.unverified_numbers,
                abstained=result.abstained, llm_failed=result.llm_failed,
                **shape_if_measured(result.answer, measured=False))
        return result

    evidence_text = format_for_llm(packet)
    # 적합도는 **막는 판정이 아니라 응답 계약**이다. 답변 근거 0건만 답을 막는다(위).
    result.weak_evidence = bool(confidence is not None and confidence.weak)
    system_prompt, user_prompt = build_prompts(query, evidence_text, user_query,
                                               weak_evidence=result.weak_evidence,
                                               answer_context=answer_context, profile=profile)

    # 시도는 여기서 시작한다 — 호출이 실패해도 어느 백엔드에 물었는지는 남는다(§3.3).
    result.llm_provider = getattr(llm_svc, "provider", None)
    result.llm_model = getattr(llm_svc, "model", None)
    try:
        import time
        llm_start = time.time()
        llm_result = await llm_svc.generate_full(system_prompt, user_prompt)
        result.answer = llm_result.text
        _u = llm_result.usage
        result.llm_usage = _u
        result.usage = {"input_tokens": _u.input_tokens, "output_tokens": _u.output_tokens,
                        "cost_usd": _u.cost_usd, "model": _u.model,
                        "provider": result.llm_provider,
                        "served_model": getattr(_u, "served_model", None)}
        result.timing_ms["llm_ms"] = int((time.time() - llm_start) * 1000)
        _verify(result, packet, evidence_text, query, user_query, answer_context)
        if profile is not None:
            # 크기는 **코드가 센다**. 넘쳐도 줄이지 않는다 — 생성한 글을 그대로 내보내고 `over_cap` 으로
            # 알린다(SPEC-nexus-answer-format-no-shortening). 모델 호출은 한 번뿐이다.
            result.format = format_report(result.answer, profile)
    except Exception as e:
        # 예외는 **여기서만** 분류한다. 이 자리를 지나면 남는 것은 문자열뿐이고, 문자열은
        # 공급자가 바꾼다 (nexus/llm/failure.py).
        result.llm_failure_reason = classify_failure(e)
        logger.error("llm_generation_failed", error=str(e), reason=result.llm_failure_reason)
        result.llm_failed = True
        result.answer = (
            "답변을 생성할 수 없습니다. 아래 근거를 직접 확인해주세요.\n\n"
            + evidence_text
        )
        if profile is not None:
            result.format = unmeasured_format(profile)

    if spans is not None:
        # 답변 모양(감사 B2 — FP5 계측기를 라이브에 꽂는다). **판정이 아니라 기록**이고,
        # 기권·생성실패면 문자열이 고정 안내문이라 같은 키를 `None` 으로 남긴다.
        measured = (not result.abstained) and (not result.llm_failed)
        spans.add_answer(
            n_in=len(packet.snippets), n_citations=len(result.citations),
            unverified_citations=result.unverified_citations,
            unverified_numbers=result.unverified_numbers,
            abstained=result.abstained, llm_failed=result.llm_failed,
            **shape_if_measured(result.answer, measured=measured))

    return result
