"""어느 백엔드·모델이 답했나 — SPEC-nexus-llm-call-record U1 (§3.1–§3.3, §4, §5).

지키는 것: 응답이 밝힌 모델만 적고 설정값을 베끼지 않는다(I1) · 브리지는 이름을 판정하지 않고 넘긴다 ·
이름이 여럿이면 추측하지 않는다 · 시도하지 않은 요청은 다섯 칸이 비고, 시도한 요청은 백엔드가 남는다 ·
빈 응답 모델에는 사유가 붙는다 · 브리지 토큰·비용은 계속 비어 있다(I3) · 응답의 기존 키는 그대로다(I2).
"""

from __future__ import annotations

import json
import types

import httpx
import pytest

from nexus.providers import llm
from nexus.providers.llm import LLMService, Usage, bridge_served
from nexus.search.signals import SERVED_MISSING, extract_signals, llm_call_record, model_name
from nexus.tools.claude_llm_bridge import MAX_MODELS, generate_outcome

_MODEL = "claude-sonnet-4-6"
_PRICING = {_MODEL: {"input_per_mtok": 3.0, "output_per_mtok": 15.0}}


# ── §3.1 Anthropic 백엔드: 응답의 `model` ─────────────────────────────────────

def _anthropic(monkeypatch, message_model, *, stream=False):
    monkeypatch.delenv("NEXUS_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    monkeypatch.setenv("NEXUS_LLM_MODEL", _MODEL)
    fields = {"content": [types.SimpleNamespace(text="답")],
              "usage": types.SimpleNamespace(input_tokens=10, output_tokens=5)}
    if message_model is not None:
        fields["model"] = message_model
    message = types.SimpleNamespace(**fields)

    class _Stream:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        @property
        def text_stream(self):
            async def gen():
                yield "답"
            return gen()

        async def get_final_message(self):
            return message

    class _Messages:
        async def create(self, **kw):
            return message

        def stream(self, **kw):
            return _Stream()

    svc = LLMService(pricing=_PRICING)
    svc._backend._get_client = lambda: types.SimpleNamespace(messages=_Messages())
    return svc


@pytest.mark.parametrize("stream", [False, True], ids=["full", "stream"])
async def test_anthropic_takes_the_model_the_response_names_not_the_configured_one(monkeypatch, stream):
    svc = _anthropic(monkeypatch, "claude-sonnet-4-6-20261101")
    if stream:
        sink: list = []
        _ = [c async for c in svc.stream("s", "u", usage_out=sink)]
        usage = sink[0]
    else:
        usage = (await svc.generate_full("s", "u")).usage
    assert usage.served_model == "claude-sonnet-4-6-20261101"
    assert usage.model == _MODEL


@pytest.mark.parametrize("stream", [False, True], ids=["full", "stream"])
async def test_anthropic_without_a_model_field_is_none_not_the_configured_name(monkeypatch, stream):
    svc = _anthropic(monkeypatch, None)
    if stream:
        sink: list = []
        _ = [c async for c in svc.stream("s", "u", usage_out=sink)]
        usage = sink[0]
    else:
        usage = (await svc.generate_full("s", "u")).usage
    assert usage.served_model is None


# ── §3.2 브리지: 이름을 판정하지 않고 넘긴다 ─────────────────────────────────

def _result(**extra) -> str:
    return json.dumps({"type": "result", "is_error": False, "result": "답", **extra})


def test_the_bridge_passes_the_one_model_name():
    status, body = generate_outcome(0, _result(modelUsage={"claude-haiku-5-5": {"outputTokens": 4}}), "")
    assert status == 200 and body == {"text": "답", "models": ["claude-haiku-5-5"]}


def test_the_bridge_passes_several_names_sorted_and_does_not_pick():
    _, body = generate_outcome(0, _result(modelUsage={"b-model": {}, "a-model": {}}), "")
    assert body["models"] == ["a-model", "b-model"]


def test_the_bridge_caps_the_list():
    names = {f"m{i:02d}": {} for i in range(MAX_MODELS + 3)}
    _, body = generate_outcome(0, _result(modelUsage=names), "")
    assert body["models"] == sorted(names)[:MAX_MODELS]


def test_the_bridge_does_not_judge_the_name():
    """이름 규칙은 Nexus 가 본다 — 브리지가 거르면 `rejected_name` 과 `not_reported` 가 섞인다."""
    _, body = generate_outcome(0, _result(modelUsage={"bad name!": {}}), "")
    assert body["models"] == ["bad name!"]


@pytest.mark.parametrize("model_usage", [{}, None, "x", ["a"]], ids=["empty", "missing", "str", "list"])
def test_the_bridge_without_a_usable_model_usage(model_usage):
    extra = {} if model_usage is None else {"modelUsage": model_usage}
    _, body = generate_outcome(0, _result(**extra), "")
    if model_usage == {}:
        assert body["models"] == []
    else:
        assert "models" not in body
    assert body["text"] == "답"


def test_the_bridge_never_returns_usage_or_cost():
    _, body = generate_outcome(0, _result(modelUsage={"m": {}}, usage={"input_tokens": 9},
                                          total_cost_usd=0.5), "")
    assert set(body) == {"text", "models"}


def test_bridge_error_bodies_are_unchanged():
    out = json.dumps({"type": "result", "is_error": True, "api_error_status": 404,
                      "result": "no such model", "modelUsage": {"m": {}}})
    assert generate_outcome(1, out, "") == (404, {"error": "no such model"})


@pytest.mark.parametrize("body,expected", [
    ({"text": "t", "models": ["m1"]}, ("m1", 1)),
    ({"text": "t", "models": ["m1", "m2"]}, (None, 2)),
    ({"text": "t", "models": []}, (None, None)),
    ({"text": "t"}, (None, None)),
])
def test_nexus_reads_the_bridge_names(body, expected):
    assert bridge_served(body) == expected


@pytest.fixture
def bridge(monkeypatch):
    replies: list = []

    def handler(request):
        return httpx.Response(200, json=replies.pop(0))
    monkeypatch.setenv("NEXUS_LLM_PROVIDER", "claude-code")
    monkeypatch.setenv("NEXUS_LLM_BRIDGE_URL", "http://bridge.test:8900")
    monkeypatch.setenv("NEXUS_LLM_MODEL", _MODEL)
    monkeypatch.setattr(llm, "_bridge_transport", lambda: httpx.MockTransport(handler))
    return replies


async def test_bridge_backend_one_name_is_the_served_model_and_tokens_stay_empty(bridge):
    bridge.append({"text": "답", "models": ["claude-opus-5-5"]})
    usage = (await LLMService(pricing=_PRICING).generate_full("s", "u")).usage
    assert usage.served_model == "claude-opus-5-5" and usage.served_models_seen == 1
    assert (usage.input_tokens, usage.output_tokens, usage.cost_usd) == (None, None, None)


async def test_bridge_backend_several_names_leave_it_empty(bridge):
    bridge.append({"text": "답", "models": ["a", "b"]})
    usage = (await LLMService(pricing=_PRICING).generate_full("s", "u")).usage
    assert usage.served_model is None and usage.served_models_seen == 2


async def test_an_older_bridge_without_names(bridge):
    bridge.append({"text": "답"})
    usage = (await LLMService(pricing=_PRICING).generate_full("s", "u")).usage
    assert usage.served_model is None and usage.served_models_seen is None


# ── §3.3 기록 ────────────────────────────────────────────────────────────────

_SVC = types.SimpleNamespace(provider="claude-code", model=_MODEL)


def _usage(served=None, seen=None):
    return Usage(None, None, None, _MODEL, served_model=served, served_models_seen=seen)


def _rw(served=None, called=True):
    return types.SimpleNamespace(called=called, changed=False, query="q", sha256="",
                                 usage=_usage(served) if called else None)


def test_answer_and_rewrite_both_named():
    out = llm_call_record(llm=_SVC, answer_called=True, answer_usage=_usage("m-a", 1),
                          rewrite=_rw("m-r"))
    assert out == {"llm_provider": "claude-code", "llm_model": _MODEL, "llm_model_served": "m-a",
                   "llm_served_missing": None, "rewrite_model_served": "m-r"}


@pytest.mark.parametrize("usage,reason", [
    (None, "call_failed"),
    (_usage(None, 2), "several_models"),
    (_usage(None, None), "not_reported"),
    (_usage("has space", 1), "rejected_name"),
])
def test_a_missing_served_model_says_why(usage, reason):
    out = llm_call_record(llm=_SVC, answer_called=True, answer_usage=usage, rewrite=None)
    assert out["llm_model_served"] is None and out["llm_served_missing"] == reason
    assert out["llm_provider"] == "claude-code" and out["llm_model"] == _MODEL
    assert reason in SERVED_MISSING


def test_no_call_attempted_leaves_all_five_empty():
    out = llm_call_record(llm=_SVC, answer_called=False, answer_usage=None, rewrite=None)
    assert set(out.values()) == {None}
    out = llm_call_record(llm=_SVC, answer_called=False, answer_usage=None,
                          rewrite=_rw(called=False))
    assert set(out.values()) == {None}


def test_a_rewrite_then_no_evidence_still_names_the_backend():
    out = llm_call_record(llm=_SVC, answer_called=False, answer_usage=None, rewrite=_rw("m-r"))
    assert out["llm_provider"] == "claude-code" and out["llm_model"] == _MODEL
    assert out["rewrite_model_served"] == "m-r"
    assert out["llm_model_served"] is None and out["llm_served_missing"] is None


def test_a_configured_model_failing_the_rule_is_empty_but_the_provider_stays():
    svc = types.SimpleNamespace(provider="anthropic", model="bad model name")
    out = llm_call_record(llm=svc, answer_called=True, answer_usage=_usage("m", 1), rewrite=None)
    assert out["llm_model"] is None and out["llm_provider"] == "anthropic"


@pytest.mark.parametrize("name,ok", [
    ("claude-sonnet-4-6", True), ("claude-opus-5-5[1m]", True), ("org/model:v1@x", True),
    ("", False), ("a b", False), ("x" * 101, False), ("모델", False), (None, False),
])
def test_the_name_rule(name, ok):
    assert (model_name(name) is not None) is ok
    if ok:
        assert model_name(name) == name


def _search_result():
    return types.SimpleNamespace(hits=[], graph=None, route_used="hybrid_only")


def _answer(**kw):
    base = dict(citations=[], unverified_citations=0, llm_failed=False, usage=None,
                llm_provider=None, llm_model=None, llm_usage=None)
    base.update(kw)
    return types.SimpleNamespace(**base)


def _sig(answer=None, **kw):
    return extract_signals(_search_result(), answer, path="p", tenant="t", clearance="I",
                           query="q", **kw)


def test_signals_read_what_generate_answer_left():
    sig = _sig(_answer(llm_provider="claude-code", llm_model=_MODEL,
                       llm_usage=_usage("m-a", 1), usage={"model": _MODEL}))
    assert (sig.llm_provider, sig.llm_model, sig.llm_model_served, sig.llm_served_missing) == \
        ("claude-code", _MODEL, "m-a", None)


def test_signals_for_a_failed_answer_call():
    sig = _sig(_answer(llm_provider="claude-code", llm_model=_MODEL, llm_failed=True))
    assert sig.llm_provider == "claude-code" and sig.llm_served_missing == "call_failed"


def test_signals_for_search_only_and_the_no_evidence_abstention_are_empty():
    for sig in (_sig(None), _sig(_answer(abstained=True))):
        assert (sig.llm_provider, sig.llm_model, sig.llm_model_served, sig.llm_served_missing,
                sig.rewrite_model_served) == (None,) * 5


def test_signals_for_the_stream_surface_take_explicit_values():
    sig = _sig(None, llm=_SVC, answer_called=True, answer_usage=None)
    assert sig.llm_provider == "claude-code" and sig.llm_served_missing == "call_failed"
    sig = _sig(None, llm=_SVC, answer_called=True, answer_usage=_usage("m-s", 1))
    assert sig.llm_model_served == "m-s"
    sig = _sig(None, llm=_SVC, answer_called=False, answer_usage=None)
    assert sig.llm_provider is None


def test_signals_for_a_search_request_that_rewrote():
    sig = _sig(None, llm=_SVC, rewrite=_rw("m-r"))
    assert sig.llm_provider == "claude-code" and sig.rewrite_model_served == "m-r"


# ── 응답 표면 (I2) ────────────────────────────────────────────────────────────

_OLD_USAGE_KEYS = {"input_tokens", "output_tokens", "cost_usd", "model"}


class _FakeLLM:
    configured = True
    provider = "claude-code"
    model = _MODEL

    def __init__(self, fail=False):
        self.fail = fail

    async def generate_full(self, system, user):
        from nexus.providers.llm import LLMResult
        if self.fail:
            raise RuntimeError("bridge down")
        return LLMResult(text="정원은 30 이다 [출처: 절차서, §4]", usage=_usage("m-served", 1))

    async def stream(self, system, user, usage_out=None):
        if self.fail:
            raise RuntimeError("bridge down")
        yield "정원은 30 이다 [출처: 절차서, §4]"
        if usage_out is not None:
            usage_out.append(_usage("m-served", 1))


_TOKEN = "y" * 40
_AUTH = {"Authorization": "Bearer " + _TOKEN}


@pytest.fixture
def wired(monkeypatch):
    from fastapi.testclient import TestClient

    from nexus import api, db
    from nexus.search.evidence_packet import EvidencePacket, EvidenceSnippet
    from nexus.search.hybrid import SearchResult

    monkeypatch.setenv("NEXUS_DEV_TOKEN", _TOKEN)
    rows: list = []
    state = {"fail": False}

    async def _noop(*a, **k):
        return None

    async def _search(*a, **k):
        return SearchResult(route_used="keyword_only", timing_ms={"total_ms": 1})

    async def _packet(*a, **k):
        return EvidencePacket(snippets=[EvidenceSnippet(
            chunk_rid="c1", doc_rid="d1", doc_title="절차서", section_path="§4",
            source_uri="t:sop.md", text="정원은 30 이다.", score=1.0,
            classification="INTERNAL", full_text="정원은 30 이다.")],
            searched_tenants=["default"], prompt_version="a1b2c3d4e5f6")

    async def _record(sig, **k):
        rows.append(sig)

    monkeypatch.setattr(api, "_load_config", lambda *a, **k: {})
    monkeypatch.setattr(api, "embedding_service_from_config", lambda *a, **k: None)
    monkeypatch.setattr(api.db, "get_pool", _noop)
    monkeypatch.setattr(api, "PostgresGraphRepository", lambda *a, **k: None)
    monkeypatch.setattr(api, "_load_gazetteer", lambda *a, **k: {})
    monkeypatch.setattr(api, "_build_entity_patterns", lambda *a, **k: {})
    monkeypatch.setattr(api, "find_entities_in_text", lambda *a, **k: [])
    monkeypatch.setattr(api, "hybrid_search", _search)
    monkeypatch.setattr(api, "packet_for_answer", _packet)
    monkeypatch.setattr(api, "record_search", _record)
    monkeypatch.setattr(api, "LLMService", lambda *a, **k: _FakeLLM(fail=state["fail"]))
    saved = db._pool
    try:
        yield TestClient(api.app), rows, state
    finally:
        db._pool = saved


def _post_answer(client):
    r = client.post("/search/answer", json={"query": "정원은"}, headers=_AUTH)
    assert r.status_code == 200
    return r.json()["data"]


def _post_stream(client) -> dict:
    done, event = {}, ""
    with client.stream("POST", "/search/answer/stream", json={"query": "정원은"},
                       headers=_AUTH) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event == "done":
                done = json.loads(line[6:])
    return done


@pytest.mark.parametrize("surface", ["answer", "stream"])
def test_usage_gains_exactly_provider_and_served_model(wired, surface):
    client, rows, _ = wired
    data = _post_answer(client) if surface == "answer" else _post_stream(client)
    usage = data["usage"]
    assert set(usage) == _OLD_USAGE_KEYS | {"provider", "served_model"}
    assert usage["model"] == _MODEL and usage["provider"] == "claude-code"
    assert usage["served_model"] == "m-served"
    (row,) = rows
    assert (row.llm_provider, row.llm_model, row.llm_model_served) == \
        ("claude-code", _MODEL, "m-served")


@pytest.mark.parametrize("surface", ["answer", "stream"])
def test_a_failed_call_keeps_usage_none_and_the_row_names_the_backend(wired, surface):
    client, rows, state = wired
    state["fail"] = True
    data = _post_answer(client) if surface == "answer" else _post_stream(client)
    assert data["usage"] is None
    (row,) = rows
    assert row.llm_provider == "claude-code" and row.llm_served_missing == "call_failed"


def test_the_a2a_artifact_does_not_gain_the_new_fields():
    from nexus.a2a.mapping import build_grounded_artifact
    from nexus.llm.answer import AnswerResult

    plain = AnswerResult(answer="a", evidence_snippets=[{"text": "t"}])
    named = AnswerResult(answer="a", evidence_snippets=[{"text": "t"}], llm_provider="claude-code",
                         llm_model=_MODEL, llm_usage=_usage("m", 1),
                         usage={"model": _MODEL, "provider": "claude-code", "served_model": "m"})
    def shape(result):
        artifact, state, reason = build_grounded_artifact(result, "t", "INTERNAL")
        return {k: v for k, v in artifact.items() if k != "artifactId"}, state, reason

    assert shape(plain) == shape(named)
