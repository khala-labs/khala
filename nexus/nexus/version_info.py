"""`GET /version` 의 본문 (SPEC-nexus-llm-call-record §3.4).

이 배포가 **무엇으로** 답하는가 — 기동 커밋 · 프롬프트 버전 · 검색 핑거프린트 · 임베딩 세대 ·
LLM 설정 · 단가가 없는 모델. 순수 함수다: 넘겨받은 설정과 환경 변수만 읽고 DB 는 읽지 않는다
(`corpus_version` 은 테넌트마다 다르고 쿼리가 필요하므로 답변마다 그대로 있다).

⛔ **필드 하나의 실패가 본문을 죽이지 않는다**(I6). 각 필드를 따로 계산하고, 계산이 예외를 내면
그 필드를 `null` 로 두고 이름을 `errors` 에 적는다. 진단 화면이 진단 대상 때문에 안 뜨면 안 된다.

⚠ 이 본문은 배포 설정(설정 모델 · 쓰는 백엔드 · 유료 키 사용 여부)을 드러내므로 라우트는 인증 뒤에
둔다. 테넌트 데이터와 principal 이름은 싣지 않는다.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Any

#: 유료 백엔드. 단가가 없으면 비용이 조용히 null 이 되는 쪽이다 (§3.4). `claude-code` 는 청구되지 않는다.
PAID_PROVIDERS = ("anthropic",)


def started_at_commit(env: Mapping[str, str]) -> str | None:
    """컨테이너가 **뜰 때** 의 커밋. 지금 도는 코드가 아니다 — dev 앱은 `--reload` 로 코드가 움직인다."""
    value = (env.get("NEXUS_BUILD_COMMIT") or "").strip()
    return value or None


def llm_section(config: dict) -> dict:
    """설정 모델 · 프로세스 기본 백엔드 · 쓰이는 백엔드 집합.

    principal 은 로드된 설정(`AuthConfig.principals`)에만 있다. 제 백엔드가 없는 principal 은 프로세스
    기본값으로 풀리므로 기본값은 언제나 집합에 든다. dev 상자의 `NEXUS_DEV_LLM_PROVIDER` 는 그것이
    붙는 `local-dev` 항목을 통해 나타난다(`auth/config.py`).
    """
    from nexus.auth.config import AuthConfig
    from nexus.providers.backend_choice import principal_provider, process_default
    from nexus.providers.llm import LLMService

    default = process_default()
    in_use = {default}
    for p in AuthConfig.from_dict(config).principals:
        in_use.add(principal_provider(p, str(p.get("name", "?"))) or default)
    return {
        # 프로세스 전체의 설정 모델이다 — principal 마다 갈리지 않는다(§7 의 가정, U2 테스트가 고정).
        "model": os.getenv("NEXUS_LLM_MODEL") or LLMService.DEFAULT_MODEL,
        "default_provider": default,
        "providers_in_use": sorted(in_use),
    }


def llm_pricing(config: dict, llm: dict) -> dict:
    """단가가 있는 모델 · 유료 백엔드가 쓰는데 단가가 없는 설정 모델.

    **잘 갖춰진 단가**는 `compute_cost` 의 규칙을 그대로 쓴다 — `compute_cost(1, 1, model, pricing)` 가
    None 이 아니면 된다. 규칙을 여기 다시 적으면 두 판정이 생긴다.
    """
    from nexus.providers.llm import compute_cost

    raw = (config.get("llm") or {}).get("pricing")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise TypeError(f"llm.pricing must be a mapping, got {type(raw).__name__}")
    priced = sorted(m for m in raw if isinstance(m, str) and compute_cost(1, 1, m, raw) is not None)
    unpriced: list[str] = []
    model = llm["model"]
    if (any(p in PAID_PROVIDERS for p in llm["providers_in_use"])
            and compute_cost(1, 1, model, raw) is None):
        unpriced.append(model)
    return {"priced": priced, "unpriced": unpriced}


def build_version(config: dict | None, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """`/version` 본문. 필드마다 따로 계산하고, 실패한 필드는 null + `errors` 에 이름."""
    cfg = config or {}
    environ = os.environ if env is None else env
    out: dict[str, Any] = {}
    errors: list[str] = []

    def field(name: str, compute: Callable[[], Any]) -> None:
        try:
            out[name] = compute()
        except Exception:  # noqa: BLE001 — 진단 필드 하나가 본문을 죽일 수 없다(I6)
            out[name] = None
            errors.append(name)

    def _prompt_version() -> str:
        from nexus.llm.prompt_version import prompt_version
        return prompt_version()

    def _rewrite_sha() -> str:
        from nexus.llm.prompt_version import rewrite_prompt_sha
        return rewrite_prompt_sha()

    def _fingerprint() -> str:
        from nexus.search.versions import search_fingerprint
        return search_fingerprint(cfg)

    def _embedding_model() -> str:
        from nexus.providers.embedding import embedding_service_from_config
        return embedding_service_from_config(cfg).model

    def _embedding_column() -> str:
        from nexus.index.vector_index import configured_column
        return configured_column(cfg)

    field("started_at_commit", lambda: started_at_commit(environ))
    field("prompt_version", _prompt_version)
    field("rewrite_prompt_sha", _rewrite_sha)
    field("search_fingerprint", _fingerprint)
    field("embedding_model", _embedding_model)
    field("embedding_column", _embedding_column)
    field("llm", lambda: llm_section(cfg))
    # 백엔드 집합을 못 구하면 단가 판정도 못 한다 — 빈 `unpriced` 로 "문제없음" 을 말하지 않고 같이 실패한다.
    field("llm_pricing", lambda: llm_pricing(cfg, out["llm"] if out.get("llm") is not None
                                             else llm_section(cfg)))
    out["errors"] = errors
    return out
