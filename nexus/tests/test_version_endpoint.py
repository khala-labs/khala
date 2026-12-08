"""`GET /version` — SPEC-nexus-llm-call-record §3.4, U2.

이 배포가 무엇으로 답하는가를 한 곳에서 보여 준다. 본문은 순수 함수(`version_info.build_version`)가
만들고, 라우트는 인증 뒤에 있다(`/status` 는 그대로 열려 있다).
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests._auth_env import clear_principal_env

pytestmark = pytest.mark.usefixtures("isolate_auth_env")

ROOT = Path(__file__).resolve().parents[1]
_TOKEN = "v" * 40
_AUTH = {"Authorization": "Bearer " + _TOKEN}
_PRICE = {"input_per_mtok": 3, "output_per_mtok": 15}


@pytest.fixture
def env(monkeypatch):
    """배포 설정이 새어 들지 않게 식별 정보 환경변수를 지우고, 백엔드·모델을 고정한다."""
    clear_principal_env(monkeypatch)
    monkeypatch.setenv("NEXUS_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("NEXUS_LLM_MODEL", "model-a")
    monkeypatch.delenv("NEXUS_BUILD_COMMIT", raising=False)
    return monkeypatch


def _build(config, environ=None):
    from nexus.version_info import build_version
    return build_version(config, environ if environ is not None else {})


# ── 라우트: 인증 ────────────────────────────────────────────────────────────

@pytest.fixture
def client(env):
    from fastapi.testclient import TestClient

    from nexus import api, db

    env.setenv("NEXUS_DEV_TOKEN", _TOKEN)
    env.setattr(api, "_load_config", lambda *a, **k: {"auth": {"mode": "enforced"}})
    saved = db._pool
    try:
        yield TestClient(api.app)
    finally:
        db._pool = saved


def test_version_refuses_a_caller_without_a_token(client):
    assert client.get("/version").status_code == 401


def test_version_answers_a_caller_with_a_token(client):
    r = client.get("/version", headers=_AUTH)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["llm"]["model"] == "model-a"
    assert data["errors"] == []


def test_status_stays_open_and_does_not_grow_the_version_fields(client, monkeypatch):
    """`/status` 는 바뀌지 않는다 — 인증 없이 열려 있고 `/version` 의 필드를 싣지 않는다."""
    from nexus import api

    async def _down():
        return False

    monkeypatch.setattr(api.db, "check_connection", _down)
    r = client.get("/status")
    assert r.status_code == 200
    keys = set(r.json()["data"])
    assert {"auth_mode", "anonymous", "db_connected", "ollama_connected", "tempo_connected"} <= keys
    assert not keys & {"started_at_commit", "prompt_version", "rewrite_prompt_sha",
                       "search_fingerprint", "llm", "llm_pricing", "errors"}


# ── 기동 커밋 ──────────────────────────────────────────────────────────────

def test_started_at_commit_is_the_environment_value(env):
    assert _build({}, {"NEXUS_BUILD_COMMIT": "abc123def456"})["started_at_commit"] == "abc123def456"


@pytest.mark.parametrize("environ", [{}, {"NEXUS_BUILD_COMMIT": ""}, {"NEXUS_BUILD_COMMIT": "  "}])
def test_started_at_commit_is_null_when_unset_nothing_is_guessed(env, environ):
    assert _build({}, environ)["started_at_commit"] is None


def test_compose_passes_the_build_commit_to_the_app_service():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    app_env = compose["services"]["nexus-app"]["environment"]
    assert "NEXUS_BUILD_COMMIT" in app_env


def test_task_up_sets_the_build_commit_from_git():
    tasks = yaml.safe_load((ROOT.parent / "Taskfile.yml").read_text(encoding="utf-8"))
    up_env = tasks["tasks"]["up"]["env"]
    assert "git rev-parse" in up_env["NEXUS_BUILD_COMMIT"]["sh"]


# ── 버전 값 ────────────────────────────────────────────────────────────────

def test_prompt_versions_are_the_loaded_code_values(env):
    from nexus.llm.prompt_version import prompt_version, rewrite_prompt_sha

    body = _build({})
    assert body["prompt_version"] == prompt_version()
    assert body["rewrite_prompt_sha"] == rewrite_prompt_sha()


def test_prompt_version_is_the_value_an_answer_writes_into_its_signals(env):
    """`/version` 의 값과 `search_log.prompt_version` 이 같은 것을 가리켜야 둘을 맞대 읽을 수 있다.

    값은 공유 접합부가 근거 묶음에 찍는다(`search/reconcile.py`) — 여기서는 그 함수를 실제로
    거쳐 찍힌 값이 신호까지 가는지 본다.
    """
    from nexus.llm.prompt_version import prompt_version
    from nexus.search.evidence_packet import EvidencePacket, EvidenceSnippet
    from nexus.search.hybrid import SearchResult
    from nexus.search.signals import extract_signals

    packet = EvidencePacket(snippets=[EvidenceSnippet(
        chunk_rid="c1", doc_rid="d1", doc_title="t", section_path="§1", source_uri="t:a.md",
        text="정원은 30 이다.", score=1.0, classification="INTERNAL")])
    packet.prompt_version = prompt_version()        # reconcile.py 가 하는 것과 같은 호출

    from nexus.llm.answer import AnswerResult

    answer = AnswerResult(answer="정원은 30 이다.")
    answer.prompt_version = packet.prompt_version     # generate_answer 가 패킷에서 옮기는 값
    sig = extract_signals(SearchResult(route_used="keyword_only"), answer, path="api",
                          tenant="default", clearance="INTERNAL", query="q")
    assert sig.prompt_version == _build({})["prompt_version"]


def test_search_fingerprint_follows_the_loaded_config(env):
    from nexus.search.versions import search_fingerprint

    cfg = {"search": {"top_k": 7}}
    assert _build(cfg)["search_fingerprint"] == search_fingerprint(cfg)
    assert _build(cfg)["search_fingerprint"] != _build({"search": {"top_k": 8}})["search_fingerprint"]


# ── LLM 설정 ───────────────────────────────────────────────────────────────

def test_a_principal_without_its_own_provider_resolves_to_the_process_default(env):
    cfg = {"auth": {"principals": [{"name": "reader", "token_sha256": "0" * 64}]}}
    llm = _build(cfg)["llm"]
    assert llm["default_provider"] == "anthropic"
    assert llm["providers_in_use"] == ["anthropic"]


def test_the_dev_provider_shows_up_through_the_local_dev_principal(env):
    env.setenv("NEXUS_DEV_LLM_PROVIDER", "claude-code")
    env.setenv("NEXUS_DEV_TOKEN", _TOKEN)
    assert _build({})["llm"]["providers_in_use"] == ["anthropic", "claude-code"]


def test_without_a_dev_token_the_dev_provider_names_no_principal(env):
    """`NEXUS_DEV_LLM_PROVIDER` 만으로는 principal 이 생기지 않는다 — 토큰이 `local-dev` 를 만든다."""
    env.setenv("NEXUS_DEV_LLM_PROVIDER", "claude-code")
    assert _build({})["llm"]["providers_in_use"] == ["anthropic"]


def test_every_principal_resolves_to_the_same_configured_model(env):
    """§7 의 가정을 고정한다 — 모델은 principal 마다 갈리지 않는다.

    principal 별 모델이 생기면 `/version` 은 설정된 모델을 전부 적어야 하고, 이 테스트가 먼저 깨진다.
    """
    from nexus.auth.config import AuthConfig
    from nexus.providers.backend_choice import principal_provider, process_default
    from nexus.providers.llm import LLMService

    env.setenv("NEXUS_DEV_LLM_PROVIDER", "claude-code")
    env.setenv("NEXUS_DEV_TOKEN", _TOKEN)
    cfg = {"auth": {"principals": [{"name": "reader", "token_sha256": "0" * 64}]}}
    principals = AuthConfig.from_dict(cfg).principals
    models = {LLMService(provider=principal_provider(p, p["name"]) or process_default(),
                         pricing={}).model for p in principals}
    assert len(principals) == 2
    assert models == {_build(cfg)["llm"]["model"]}


# ── 단가 ───────────────────────────────────────────────────────────────────

def test_a_priced_model_is_listed_and_nothing_is_unpriced(env):
    body = _build({"llm": {"pricing": {"model-a": _PRICE}}})
    assert body["llm_pricing"] == {"priced": ["model-a"], "unpriced": []}


def test_an_anthropic_model_without_a_price_is_unpriced(env):
    body = _build({"llm": {"pricing": {"other": _PRICE}}})
    assert body["llm_pricing"] == {"priced": ["other"], "unpriced": ["model-a"]}


def test_a_missing_pricing_table_is_empty_so_the_anthropic_model_is_unpriced(env):
    assert _build({})["llm_pricing"] == {"priced": [], "unpriced": ["model-a"]}


def test_the_bridge_alone_never_makes_a_model_unpriced(env):
    """`claude-code` 는 청구되지 않는다 — 단가가 없어도 비용이 '조용히 빠지는' 일이 없다."""
    env.setenv("NEXUS_LLM_PROVIDER", "claude-code")
    assert _build({})["llm_pricing"] == {"priced": [], "unpriced": []}


def test_an_entry_missing_output_price_leaves_the_model_unpriced(env):
    body = _build({"llm": {"pricing": {"model-a": {"input_per_mtok": 3}}}})
    assert body["llm_pricing"] == {"priced": [], "unpriced": ["model-a"]}


def test_keys_that_are_not_strings_are_left_out_of_priced(env):
    body = _build({"llm": {"pricing": {7: _PRICE, "model-a": _PRICE}}})
    assert body["llm_pricing"]["priced"] == ["model-a"]


def test_a_pricing_table_that_is_not_a_mapping_fails_only_that_field(client, monkeypatch):
    """I6 — 필드 하나의 실패는 `null` + `errors` 이고, 본문은 200 으로 나간다."""
    from nexus import api

    cfg = {"auth": {"mode": "enforced"}, "llm": {"pricing": ["not", "a", "dict"]}}
    monkeypatch.setattr(api, "_load_config", lambda *a, **k: cfg)
    r = client.get("/version", headers=_AUTH)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["llm_pricing"] is None
    assert data["errors"] == ["llm_pricing"]
    assert data["llm"]["model"] == "model-a"     # 다른 필드는 그대로 계산된다
