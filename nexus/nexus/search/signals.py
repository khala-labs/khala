"""검색 품질 신호 추출(순수) + 영속(best-effort IO).

extract_signals는 SearchResult/AnswerResult에서 신호를 조립하는 순수 함수,
record_search는 structlog(항상) + best-effort DB insert(절대 raise 안 함)다.
a2a/audit.py의 record_audit 패턴을 미러링한다. 원문 query는 sha256+len으로만 기록.
"""
from __future__ import annotations

import asyncio
import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import structlog

from nexus import db
from nexus.search import evidence_share

if TYPE_CHECKING:  # 런타임 import 불필요(순환 회피) — 속성 접근만 한다
    from nexus.llm.answer import AnswerResult
    from nexus.search.hybrid import SearchResult
    from nexus.search.spans import SpanSet

log = structlog.get_logger("nexus.search.signals")


def _rewrite_prompt_sha() -> str:
    """지연 import — 프롬프트 모듈을 신호 모듈이 무조건 끌고 오지 않게."""
    from nexus.llm.prompt_version import rewrite_prompt_sha

    return rewrite_prompt_sha()

SIGNAL_EVENT = "search.signal"
# Must stay in sync with route values produced by nexus/search/router.py / hybrid_search `route_used`.
_GRAPH_ROUTES = ("hybrid_then_graph", "graph_then_hybrid")

# Strong references to fire-and-forget tasks — prevents CPython GC from collecting them before completion.
_background_tasks: set = set()


def query_sha256(query: str) -> str:
    """원문 query의 sha256 hex — 신호에 들어갈 수 있는 유일한 형태."""
    return hashlib.sha256(query.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SearchSignals:
    path: str
    tenant: str | None
    clearance: str | None
    route: str
    query_sha256: str
    query_len: int
    #: **검색이 돌려준 히트 수**(`len(hits)`)다. 응답의 `evidence_snippets` 와 **다른 것을
    #: 센다** — 뒤엣것은 모델에게 실제로 간 답변 근거 묶음이고, 청크가 히트보다 많을 수 있다.
    #:
    #: ⛔ 실측 2026-09-18, 같은 한 번의 호출: `top_k=8` → 기록 `n_snippets=8` · 응답
    #: `evidence_snippets=13`. 다른 에이전트가 이것을 관측 불일치로 읽고 장애를 의심했다.
    #: 둘은 어긋난 것이 아니라 **다른 집합**이다.
    #:
    #: ⚠ `search_span.n_snippets` 는 이름이 같은데 **근거 묶음 쪽**을 센다
    #: (`evidence_packet.py`: `len(packet.snippets)`). 한쪽을 다른 쪽에 맞추지 마라 —
    #: 맞추는 순간 기존 1,190행의 뜻이 조용히 바뀐다.
    n_snippets: int
    top_score: float | None
    n_entities: int
    graph_requested: bool
    n_graph_edges: int
    no_answer: bool
    llm_failed: bool
    latency_ms: int
    #: 재작성 흔적 (SPEC §3.5, U4). **텍스트는 없다** — 재작성문은 원 질문보다 민감하다
    #: (§3.2 항목 3 이 이력의 사실을 일부러 채워 넣는다). 해시·길이·바뀌었는가로 탐지한다.
    rewrite_applied: bool = False
    rephrased_sha256: str = ""
    rephrased_len: int = 0
    rewrite_changed: bool = False
    #: 재작성 호출의 비용 — **답변 비용과 다른 필드**이다. 같은 필드에 접으면
    #: `budget.py::measured_averages` 의 "답변 1회 비용" 이 조용히 편향된다. None = 미측정.
    rewrite_prompt_tokens: int | None = None
    rewrite_completion_tokens: int | None = None
    rewrite_cost_usd: float | None = None
    #: 어떤 코드가 이 답의 근거 묶음과 프롬프트를 만들었는가. 값은 **코드에서 파생**되므로 사람이
    #: 올릴 것이 없다(nexus/llm/prompt_version.py). 빈 문자열 = 답변 프롬프트를 안 썼다.
    #: ⛔ **응답이 실은 값을 옮긴다 — 여기서 다시 세지 않는다.** 다시 세면 둘이 갈릴 수 있다.
    #: 옛 필드 `answer_prompt_sha`(재료가 좁았다)는 더 적지 않는다 — 마이그레이션 045 참조.
    prompt_version: str = ""
    rewrite_prompt_sha: str = ""
    #: 융합에 쓰인 채널 수 (SPEC §4 I6). 1 = 단일 채널(= U3 이전의 모든 행). 채널이 늘면
    #: RRF 점수의 **절대값이 팽창**한다 — 순서는 그대로지만 `top_score` 의 크기가 달라지므로,
    #: 절대 임계값을 쓰는 쪽이 세대를 구분할 수 있어야 한다.
    fusion_channels: int = 1
    # 인용 지표(SPEC-nexus-search-signal-completeness). None = 미측정(답변 없는 경로) ≠ 0(측정된 0건).
    n_citations: int | None = None
    unverified_citations: int | None = None
    # LLM 토큰/비용(SPEC-nexus-llm-usage-persistence). None = 미측정/미가격 ≠ 0. cost 있으면 토큰도 있음.
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    #: 답변 근거가 **얼마나 잘 맞았는가**의 크기 (`search/confidence.py`). RRF 가 지워 버리는 값이라
    #: 경로에서 되살려 여기까지 들고 온다. **불리언(`weak`)을 남기지 않는다** — 그 값은 오늘의
    #: 임계값으로 계산된 것이고, 임계값을 옮기면 지나간 행의 뜻이 조용히 바뀐다. 거리와 점수는
    #: 임계값과 무관한 사실이다. 지금 임계값은 지어낸 질문 17개에서 나왔고, 다시 측정할 재료는
    #: **실사용 질문**뿐인데 그것이 매 요청마다 버려지고 있었다.
    #: None = 그 경로가 안 돌았다(못 잼) ≠ 0(측정해서 낮음).
    top_distance: float | None = None
    top_bm25: float | None = None
    #: 답변 근거가 나온 문서 중 그림을 가진 것의 수 (migration 011). ADR-0002 가 요구하는 게이트
    #: 형식 — "관측된 기록된 비율이 설정 임계를 롤링 윈도에서 넘을 때" — 의 관측 쪽이다.
    #: **기능이 아니라 세는 일이다.** 이 값으로 무엇을 짓지 않는다.
    n_image_bearing_docs: int = 0


    #: 이 조회가 **실제로 읽은 테넌트들**. `tenant` 는 귀속용 단일 값이고 이것이 범위다.
    #:
    #: ⛔ **없으면 수요 신호가 오귀속된다** (SPEC-nexus-design-corpus-cutover §5.4). 슬랙이
    #: `design_docs` 를 읽어도 행에는 `default` 만 남아, demand-pull 판단이 *"설계 코퍼스는
    #: 아무도 안 본다"* 로 읽힌다. 컷오버가 그 오귀속을 만들어 놓고 시작하는 셈이다.
    read_scope: str | None = None
    #: 이 답이 **실제로 어느 코퍼스에 기댔는가** — `design_docs:6,default:4`
    #: (SPEC-nexus-design-corpus-cutover §5.3, `search/evidence_share.py`).
    #:
    #: `read_scope` 는 **읽을 수 있었던** 범위이고 이것은 **읽은 것**이다. 둘이 갈리는 것이
    #: 관측하려던 바로 그 상태다 — 범위를 넓혀 놓고 답변 근거가 한쪽에서만 오는 경우.
    #:
    #: ⚠ 테넌트 **이름과 개수**뿐이다. 청크 본문도, rid 도, 질의도 담지 않는다.
    evidence_tenants: str | None = None
    #: 이번 요청에서 **쌓였어야 할** span 행 수(SPEC-nexus-stage-spans). `None` = 캡처 꺼짐.
    #: 값이 있는데 `search_span` 에 그만큼이 없으면 배치가 통째로 유실된 것이다 — migration
    #: 040 의 컬럼 설명 그대로다. 같은 INSERT 문 안에서 적는다: span 쓰기가 실패해도 이 값은
    #: 남아야 "유실이 보인다" 는 계약이 성립한다.
    spans_expected: int | None = None
    #: 요청자가 준 자료(`answer_context`)의 **길이와 해시**뿐이다 — 본문은 싣지 않는다(재작성문과
    #: 같은 방식이고 같은 이유다). `0` · `""` = 안 줬다. 진단 경로의 행과 설명 경로의 행을 이것으로
    #: 가른다(migration 046).
    answer_context_len: int = 0
    answer_context_sha256: str = ""
    #: 이 답이 뒤진 **코퍼스의 버전**과 **검색 핑거프린트** — 12 hex 둘(`search/versions.py`,
    #: migration 047). 응답이 실은 값을 옮긴다. 빈 문자열 = 답변 경로가 아니거나 못 셌다.
    corpus_version: str = ""
    search_fingerprint: str = ""
    #: 이 답이 **실패한 경로를 안고** 나갔는가 — 응답의 `degraded`(`hybrid.LEGS` 의 부분집합)를
    #: 그대로 옮긴다(migration 048). 응답은 이 값을 실었는데 기록에는 필드가 없어서, 벡터 경로가
    #: 죽은 답을 `top_distance IS NULL` 로만 짐작했다 — 그것은 첫 채널만 보고, 벡터를 안 쓰는
    #: 경로(`keyword_only`)와 섞인다(2026-10-01).
    #: None = 기록 안 함(필드가 생기기 전의 행 · 필드 없는 더블) ≠ `()`(기록했고 실패한 경로 없음).
    degraded: tuple[str, ...] | None = None
    #: 융합이 **문서 일치**를 셌는가(사전 등록 F1, 요청 필드 `fusion_doc_agreement`, migration 050).
    #: 검색 코드 변경은 어느 버전 필드에도 안 잡히므로(`search_fingerprint` 는 설정만 본다), 어느
    #: 요청이 처치를 받았는지는 이 필드가 아니면 기록에 없다. None = 기록 안 함(필드 전의 행 ·
    #: 필드 없는 더블) ≠ False(기록했고 꺼져 있었다).
    fusion_doc_agreement: bool | None = None
    #: 요청자가 준 **검색 글**(`search_text`)의 길이와 해시 — 본문은 싣지 않는다(`answer_context` 와
    #: 같은 방식). `query_sha256` 은 계속 질문의 값이라, 같은 질문을 다른 검색 글로 돌린 행이 이
    #: 필드로 갈린다(migration 051). `0` · `""` = 안 줬다.
    search_text_len: int = 0
    search_text_sha256: str = ""
    #: 답 형식 프로필(SPEC-nexus-answer-format-profile §3.8, migration 053). 프로필을 안 쓴 요청은
    #: 전부 None — 0 · False 가 아니다. 줄이기 호출의 비용은 답변 비용과 **다른 칸**이다.
    answer_profile: str | None = None
    format_cap: int | None = None
    visible_chars: int | None = None
    visible_chars_before: int | None = None
    over_cap: bool | None = None
    shortened: bool | None = None
    format_shorten_input_tokens: int | None = None
    format_shorten_output_tokens: int | None = None
    format_shorten_cost_usd: float | None = None
    format_shorten_ms: int | None = None
    #: 어느 백엔드·모델이 답했나 (SPEC-nexus-llm-call-record §3.3). LLM 호출을 시도하지 않았으면
    #: 넷 다 None 이다. `llm_served_missing` 은 답변 호출을 시도했는데 응답 모델이 비었을 때의 사유다.
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_model_served: str | None = None
    llm_served_missing: str | None = None
    rewrite_model_served: str | None = None


#: 모델 이름으로 저장할 수 있는 모양 (§3.3). 대괄호는 `[1m]` 같은 접미사 때문에 받는다.
_MODEL_NAME = re.compile(r"^[A-Za-z0-9._:@/\[\]-]{1,100}$")

#: `llm_served_missing` 의 값 넷 (§3.3). 이 밖의 값은 쓰지 않는다(I5).
SERVED_MISSING = ("call_failed", "several_models", "not_reported", "rejected_name")


def model_name(value) -> str | None:
    """이름 규칙을 통과한 모델 이름, 아니면 None. 고치거나 자르지 않는다."""
    return value if isinstance(value, str) and _MODEL_NAME.match(value) else None


def llm_call_record(*, llm, answer_called: bool, answer_usage, rewrite) -> dict:
    """백엔드·모델 다섯 칸 (§3.3). 순수.

    ``llm`` 은 요청의 `LLMService`(또는 provider·model 을 가진 것), ``answer_usage`` 는 답변 호출이
    돌려준 `Usage`(실패면 None). 재작성 호출과 답변 호출은 **같은 서비스**를 쓴다(§3.3).
    """
    rewrite_called = bool(rewrite is not None and getattr(rewrite, "called", False))
    out = dict(llm_provider=None, llm_model=None, llm_model_served=None,
               llm_served_missing=None, rewrite_model_served=None)
    if not (answer_called or rewrite_called) or llm is None:
        return out
    out["llm_provider"] = getattr(llm, "provider", None)
    out["llm_model"] = model_name(getattr(llm, "model", None))
    if rewrite_called:
        out["rewrite_model_served"] = model_name(
            getattr(getattr(rewrite, "usage", None), "served_model", None))
    if answer_called:
        if answer_usage is None:
            out["llm_served_missing"] = "call_failed"
        else:
            served = getattr(answer_usage, "served_model", None)
            seen = getattr(answer_usage, "served_models_seen", None)
            if served is None:
                out["llm_served_missing"] = ("several_models" if isinstance(seen, int) and seen > 1
                                             else "not_reported")
            elif model_name(served) is None:
                out["llm_served_missing"] = "rejected_name"
            else:
                out["llm_model_served"] = served
    return out


def extract_signals(
    result: SearchResult,
    answer: AnswerResult | None = None,
    *,
    path: str,
    tenant: str | None,
    clearance: str | None,
    query: str,
    read_scope=None,
    evidence=None,
    n_entities: int = 0,
    fusion_channels: int = 1,
    rewrite=None,
    latency_ms: int = 0,
    n_citations: int | None = None,
    unverified_citations: int | None = None,
    llm_failed: bool | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    cost_usd: float | None = None,
    prompt_version: str | None = None,
    answer_context: str | None = None,
    corpus_version: str | None = None,
    search_fingerprint: str | None = None,
    search_text: str | None = None,
    answer_format: dict | None = None,
    shorten_ms: int | None = None,
    llm=None,
    answer_called: bool | None = None,
    answer_usage=None,
) -> SearchSignals:
    """SearchResult(+선택 AnswerResult)와 진입점 스칼라에서 신호를 조립. 순수.

    인용 지표(n_citations/unverified_citations)와 llm_failed 는 명시 인자가 우선, 없으면
    AnswerResult 에서 유도, 그것도 없으면 None/False(미측정). 스트림은 answer 없이 명시로 넘긴다.

    `evidence` 는 **소비자가 실제로 받은 조각들**이다(답변 경로 = 패킷의 스니펫). 안 주면
    `result.hits` 로 떨어진다 — 그래야 새 호출부가 아무것도 안 해도 이 신호가 빈칸이 되지
    않는다. 답변 경로는 반드시 패킷을 넘긴다: 채운 절·페어 문서·정정 확인 패스는 랭킹을 거치지
    않으므로 히트만 세면 **답변이 기댄 코퍼스를 과소평가한다.**
    """
    hits = result.hits
    graph = result.graph
    n_graph_edges = (len(graph.edges) + len(graph.observed_edges)) if graph else 0
    route = result.route_used or ""
    n_cit = n_citations if n_citations is not None else (
        len(getattr(answer, "citations", []) or []) if answer is not None else None)
    unver = unverified_citations if unverified_citations is not None else (
        getattr(answer, "unverified_citations", None) if answer is not None else None)
    failed = llm_failed if llm_failed is not None else (
        bool(answer.llm_failed) if answer is not None else False)
    # usage 3개는 각각 독립: 명시 인자 우선, 없으면 answer.usage(dict)에서 .get 유도, 없으면 None.
    _usage = getattr(answer, "usage", None) if answer is not None else None
    ptok = prompt_tokens if prompt_tokens is not None else (
        _usage.get("input_tokens") if _usage else None)
    ctok = completion_tokens if completion_tokens is not None else (
        _usage.get("output_tokens") if _usage else None)
    cost = cost_usd if cost_usd is not None else (
        _usage.get("cost_usd") if _usage else None)
    # 형식 블록 — 명시가 우선(스트림은 `AnswerResult` 없이 기록한다), 없으면 답이 실은 값.
    fmt = answer_format if answer_format is not None else (
        getattr(answer, "format", None) if answer is not None else None)
    s_ms = shorten_ms if shorten_ms is not None else (
        getattr(answer, "shorten_ms", None) if answer is not None else None)
    s_use = (fmt or {}).get("shorten_usage") or {}
    # 백엔드·모델 (§3.3). 명시가 우선 — 스트림은 `AnswerResult` 없이 기록한다. 없으면 답이 실은 값:
    # 답변 호출을 시도했으면 `generate_answer` 가 호출 전에 provider·model 을 적어 둔다.
    _called = answer_called if answer_called is not None else bool(
        answer is not None and getattr(answer, "llm_provider", None) is not None)
    _svc = llm
    if _svc is None and _called and answer is not None:
        _svc = _Svc(answer.llm_provider, getattr(answer, "llm_model", None))
    _au = answer_usage if answer_called is not None else (
        getattr(answer, "llm_usage", None) if answer is not None else None)
    call = llm_call_record(llm=_svc, answer_called=_called, answer_usage=_au, rewrite=rewrite)
    return SearchSignals(
        read_scope=(",".join(read_scope)
                    if read_scope and not isinstance(read_scope, str) else read_scope),
        evidence_tenants=evidence_share.encode(hits if evidence is None else evidence),
        path=path,
        tenant=tenant,
        clearance=clearance,
        route=route,
        query_sha256=query_sha256(query),
        query_len=len(query),
        n_snippets=len(hits),
        top_score=hits[0].score if hits else None,
        # `SearchResult` 는 늘 `confidence` 를 갖지만(기본 팩토리), 이 함수는 덕타이핑 더블도
        # 받는다. getattr 로 없는 경우를 None 으로 접는다 — 신호 하나가 신호 전체를 죽이면 안 된다.
        top_distance=getattr(getattr(result, "confidence", None), "top_distance", None),
        top_bm25=getattr(getattr(result, "confidence", None), "top_bm25", None),
        n_entities=n_entities,
        graph_requested=route in _GRAPH_ROUTES,
        n_graph_edges=n_graph_edges,
        no_answer=len(hits) == 0,
        fusion_channels=fusion_channels,
        # 답변 경로에서만 답변 프롬프트를 쓴다. 검색 전용 경로에 그 핑거프린트를 적으면 거짓이다.
        # 답변 경로에서만 버전이 있다. 명시가 우선이고(스트림은 `AnswerResult` 없이 기록한다 — 옛 버전은
        # 그래서 이 경로의 버전을 한 번도 안 남겼다), 없으면 답이 실은 값을 옮긴다.
        prompt_version=(prompt_version if prompt_version is not None
                        else ((getattr(answer, "prompt_version", "") or "") if answer is not None
                              else "")),
        rewrite_prompt_sha=_rewrite_prompt_sha() if (rewrite and rewrite.called) else "",
        rewrite_applied=bool(rewrite and rewrite.called),
        rephrased_sha256=rewrite.sha256 if (rewrite and rewrite.changed) else "",
        rephrased_len=len(rewrite.query) if (rewrite and rewrite.changed) else 0,
        rewrite_changed=bool(rewrite and rewrite.changed),
        rewrite_prompt_tokens=getattr(getattr(rewrite, "usage", None), "input_tokens", None),
        rewrite_completion_tokens=getattr(getattr(rewrite, "usage", None), "output_tokens", None),
        rewrite_cost_usd=getattr(getattr(rewrite, "usage", None), "cost_usd", None),
        # 답변 근거가 그림 있는 문서에서 왔는가 — 게이트 신호원(migration 011). 문서 단위로 센다:
        # 같은 문서에서 스니펫이 셋 와도 "그림 있는 문서 하나" 다.
        n_image_bearing_docs=len({h.doc_rid for h in hits if getattr(h, "doc_n_images", 0) > 0}),
        llm_failed=failed,
        latency_ms=latency_ms,
        n_citations=n_cit,
        unverified_citations=unver,
        prompt_tokens=ptok,
        completion_tokens=ctok,
        cost_usd=cost,
        # `result.spans` 는 packet/answer 단계까지 같은 객체에 누적된 뒤 여기 도착한다 —
        # 이 시점의 길이가 곧 "이번 요청이 실제로 지은" span 수다.
        spans_expected=(len(result.spans.spans)
                        if getattr(result, "spans", None) is not None else None),
        # 자료는 **여기서 길이와 해시가 되고 본문은 신호 객체에 안 들어간다.**
        answer_context_len=len(answer_context or ""),
        answer_context_sha256=query_sha256(answer_context) if answer_context else "",
        # 버전 둘도 `prompt_version` 과 같은 규칙 — 명시가 우선, 없으면 답이 실은 값.
        corpus_version=_carried(corpus_version, answer, "corpus_version"),
        search_fingerprint=_carried(search_fingerprint, answer, "search_fingerprint"),
        # 결과가 실은 값을 옮긴다 — 여기서 다시 판정하지 않는다(응답과 같은 값이어야 한다).
        degraded=_degraded_of(result),
        # 같은 규칙 — 결과가 한 것. 필드가 없는 결과는 None(모름)이지 False(꺼짐)가 아니다.
        fusion_doc_agreement=getattr(result, "fusion_doc_agreement", None),
        # 자료와 같은 규칙 — 여기서 길이와 해시가 되고 본문은 신호 객체에 안 들어간다.
        search_text_len=len(search_text or ""),
        search_text_sha256=query_sha256(search_text) if search_text else "",
        answer_profile=(fmt or {}).get("profile"),
        format_cap=(fmt or {}).get("cap"),
        visible_chars=(fmt or {}).get("visible_chars"),
        visible_chars_before=(fmt or {}).get("visible_chars_before"),
        over_cap=(fmt or {}).get("over_cap"),
        shortened=(fmt or {}).get("shortened"),
        format_shorten_input_tokens=s_use.get("input_tokens"),
        format_shorten_output_tokens=s_use.get("output_tokens"),
        format_shorten_cost_usd=s_use.get("cost_usd"),
        format_shorten_ms=s_ms if fmt else None,
        **call,
    )


@dataclass(frozen=True)
class _Svc:
    """답이 적어 둔 provider·model 을 서비스 자리에 세운다."""
    provider: str | None
    model: str | None


def _degraded_of(result) -> tuple[str, ...] | None:
    """결과의 `degraded` 를 튜플로. 필드가 없는 결과는 None(모름)이지 `()`(죽은 것 없음)가 아니다."""
    value = getattr(result, "degraded", None)
    return None if value is None else tuple(value)


def _carried(explicit: str | None, answer, name: str) -> str:
    """명시한 값, 없으면 답이 실은 값, 그것도 없으면 빈 문자열. 스트림은 `AnswerResult` 없이
    기록하므로 명시로 넘긴다 — 답에서만 읽으면 그 경로의 값이 기록에 안 남는다."""
    if explicit is not None:
        return explicit
    return (getattr(answer, name, "") or "") if answer is not None else ""


async def _insert(sig: SearchSignals) -> int | None:
    """search_log에 1행 insert. **id 를 돌려준다** — span 적재가 기본키로만 부모를 겨눌 수 있게.

    이 테이블에 다른 유일키는 없다. 비유일 튜플로 매칭하면 엉뚱한 행에 자식을 붙인다.
    """
    return await db.fetch_val(
        """
        INSERT INTO search_log (
            path,
            tenant,
            read_scope,
            clearance,
            route,
            query_sha256,
            query_len,
            n_snippets,
            top_score,
            n_entities,
            graph_requested,
            n_graph_edges,
            no_answer,
            llm_failed,
            latency_ms,
            n_citations,
            unverified_citations,
            prompt_tokens,
            completion_tokens,
            cost_usd,
            n_image_bearing_docs,
            fusion_channels,
            rewrite_applied,
            rephrased_sha256,
            rephrased_len,
            rewrite_changed,
            rewrite_prompt_tokens,
            rewrite_completion_tokens,
            rewrite_cost_usd,
            prompt_version,
            rewrite_prompt_sha,
            top_distance,
            top_bm25,
            evidence_tenants,
            spans_expected,
            answer_context_len,
            answer_context_sha256,
            corpus_version,
            search_fingerprint,
            degraded,
            fusion_doc_agreement,
            search_text_len,
            search_text_sha256,
            answer_profile,
            format_cap,
            visible_chars,
            visible_chars_before,
            over_cap,
            shortened,
            format_shorten_input_tokens,
            format_shorten_output_tokens,
            format_shorten_cost_usd,
            format_shorten_ms,
            llm_provider,
            llm_model,
            llm_model_served,
            llm_served_missing,
            rewrite_model_served
        ) VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15,
            $16, $17, $18, $19, $20, $21, $22, $23, $24, $25, $26, $27, $28, $29, $30,
            $31, $32, $33, $34, $35, $36, $37, $38, $39, $40, $41, $42, $43,
            $44, $45, $46, $47, $48, $49, $50, $51, $52, $53,
            $54, $55, $56, $57, $58
        )
        RETURNING id
        """,
        sig.path, sig.tenant, sig.read_scope, sig.clearance, sig.route, sig.query_sha256,
        sig.query_len, sig.n_snippets, sig.top_score, sig.n_entities, sig.graph_requested,
        sig.n_graph_edges, sig.no_answer, sig.llm_failed, sig.latency_ms, sig.n_citations,
        sig.unverified_citations, sig.prompt_tokens, sig.completion_tokens, sig.cost_usd,
        sig.n_image_bearing_docs, sig.fusion_channels, sig.rewrite_applied,
        sig.rephrased_sha256, sig.rephrased_len, sig.rewrite_changed, sig.rewrite_prompt_tokens,
        sig.rewrite_completion_tokens, sig.rewrite_cost_usd, sig.prompt_version,
        sig.rewrite_prompt_sha, sig.top_distance, sig.top_bm25, sig.evidence_tenants,
        sig.spans_expected, sig.answer_context_len, sig.answer_context_sha256,
        sig.corpus_version, sig.search_fingerprint,
        None if sig.degraded is None else list(sig.degraded), sig.fusion_doc_agreement,
        sig.search_text_len, sig.search_text_sha256,
        sig.answer_profile, sig.format_cap, sig.visible_chars, sig.visible_chars_before,
        sig.over_cap, sig.shortened, sig.format_shorten_input_tokens,
        sig.format_shorten_output_tokens, sig.format_shorten_cost_usd, sig.format_shorten_ms,
        sig.llm_provider, sig.llm_model, sig.llm_model_served, sig.llm_served_missing,
        sig.rewrite_model_served,
    )


async def _persist(sig: SearchSignals,
                   query_text: str | None = None,
                   principal: str | None = None,
                   rewritten_text: str | None = None,
                   spans: "SpanSet | None" = None) -> None:
    """search_log에 1행 insert(+선택적 질문 보존, +선택적 span 적재). 실패는 삼킴.

    insert 가 터져도 raise 하지 않는다 — 신호 적재가 요청을 깨뜨리면 안 되고,
    `v_search_health`·`v_image_gap_signal` 은 들어온 행으로만 산다.
    """
    # 질문 보존은 **옵트인한 테넌트에서만** 일어나고, 어느 경우에도 raise 하지 않는다
    # (SPEC-nexus-query-text-retention §3.5). search_log 쓰기보다 먼저 두는 이유는 없다 —
    # 뒤에 두면 신호 적재가 실패했을 때 보존도 같이 사라지고, 둘은 독립이어야 한다.
    from nexus.search.query_retention import retain
    await retain(sig.tenant, query_text, principal)
    # 재작성문도 **같은 동의 범위·같은 만료**로 간다(SPEC §3.5). 다만 `kind` 로 갈라 둔다 —
    # 이 테이블의 존재 이유는 실사용 질문을 모으는 것이고, 기계가 쓴 문장이 구분 없이 섞이면
    # 그 코퍼스로 만든 평가셋이 자기 재작성기를 채점하게 된다.
    if rewritten_text:
        await retain(sig.tenant, rewritten_text, principal, kind="rewritten")

    row_id = None
    try:
        row_id = await _insert(sig)
    except Exception as exc:  # noqa: BLE001 - signal persistence must never break the request
        log.warning("search.signal.persist_failed", error=str(exc))

    # `search_log` 행이 먼저다(위에서 이미 커밋됐다). span 은 **자기만의 트랜잭션**에서
    # 따로 적재된다(`span_store.py` 머리말) — 부모와 한 트랜잭션이면 자식 제약 위반이
    # `spans_expected` 를 남긴 행까지 통째로 굴린다. `persist_spans` 는 절대 raise 하지 않는다.
    if spans is not None and row_id is not None:
        from nexus.search.span_store import persist_spans

        await persist_spans(row_id, spans)



async def record_search(sig: SearchSignals, *, await_persist: bool = False,
                        query_text: str | None = None,
                        principal: str | None = None,
                        rewritten_text: str | None = None,
                        spans: "SpanSet | None" = None) -> None:
    """structlog(항상, 동기) + best-effort DB 적재. 절대 raise 안 함.

    서버 경로(api/a2a)는 기본 fire-and-forget(create_task) — 응답 지연에 DB 쓰기 미가산.
    CLI는 await_persist=True — asyncio.run 종료/close_pool 이전에 적재 완료 보장.

    `query_text` 는 **`SearchSignals` 에 넣지 않는다.** 그 객체는 통째로 로그 한 줄이 되고,
    보존은 옵트인한 테넌트의 DB 행에서만 일어나야 한다(SPEC-nexus-query-text-retention §3.2).
    필드로 두면 옵트인하지 않은 배포의 로그 파일에 질문이 남는다.
    """
    log.info(
        SIGNAL_EVENT,
        path=sig.path, tenant=sig.tenant, clearance=sig.clearance, route=sig.route,
        query_sha256=sig.query_sha256, query_len=sig.query_len,
        n_snippets=sig.n_snippets, top_score=sig.top_score, n_entities=sig.n_entities,
        graph_requested=sig.graph_requested, n_graph_edges=sig.n_graph_edges,
        no_answer=sig.no_answer, llm_failed=sig.llm_failed, latency_ms=sig.latency_ms,
        n_citations=sig.n_citations, unverified_citations=sig.unverified_citations,
        prompt_tokens=sig.prompt_tokens, completion_tokens=sig.completion_tokens,
        cost_usd=sig.cost_usd,
    )
    if not db.has_pool():
        return
    if await_persist:
        await _persist(sig, query_text, principal, rewritten_text, spans)
    else:
        # Retain a strong reference so the task isn't GC'd before completion (stdlib-recommended pattern).
        task = asyncio.create_task(
            _persist(sig, query_text, principal, rewritten_text, spans))
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
