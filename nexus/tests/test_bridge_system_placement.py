"""브리지의 시스템 프롬프트 배치 (실험용 조건). 소켓·`claude` 없이 돈다."""

from __future__ import annotations

import json

import httpx
import pytest

from nexus.providers import llm as P
from nexus.tools.claude_llm_bridge import DEFAULT_PLACEMENT, build_argv, handle_generate


def _runner_ok(text="답"):
    seen = {}

    def run(argv, prompt, timeout):
        seen["argv"], seen["prompt"] = argv, prompt
        return (0, json.dumps({"type": "result", "subtype": "success", "is_error": False,
                               "result": text}, ensure_ascii=False), "")

    return run, seen


def test_the_default_still_prepends_the_system_prompt_to_the_user_turn():
    run, seen = _runner_ok()
    status, body = handle_generate({"system": "SYS", "prompt": "USER"}, None, runner=run, token="")
    assert status == 200 and body["system_placement"] == DEFAULT_PLACEMENT
    assert "SYS" in seen["prompt"] and "USER" in seen["prompt"]
    assert "--system-prompt" not in seen["argv"]


def test_system_flag_sends_the_system_prompt_apart_from_the_user_turn():
    run, seen = _runner_ok()
    status, body = handle_generate({"system": "SYS", "prompt": "USER",
                                    "system_placement": "system_flag"}, None, runner=run, token="")
    assert status == 200 and body["system_placement"] == "system_flag"
    assert seen["prompt"] == "USER"
    i = seen["argv"].index("--system-prompt")
    assert seen["argv"][i + 1] == "SYS"
    # 문 닫기 플래그는 그대로다
    assert seen["argv"][: len(build_argv(None))] == build_argv(None)


def test_an_unknown_placement_is_refused_before_claude_runs():
    run, seen = _runner_ok()
    status, _ = handle_generate({"prompt": "q", "system_placement": "sideways"}, None,
                                runner=run, token="")
    assert status == 400 and "argv" not in seen


def _bridge_transport(reply_placement: bool):
    def bridge(request: httpx.Request) -> httpx.Response:
        status, body = handle_generate(json.loads(request.content), None,
                                       runner=_runner_ok()[0], token="")
        if not reply_placement:
            body.pop("system_placement", None)   # 옛 브리지
        return httpx.Response(status, json=body)

    return lambda: httpx.MockTransport(bridge)


async def test_the_backend_asks_for_the_configured_placement(monkeypatch):
    monkeypatch.setenv("NEXUS_LLM_BRIDGE_SYSTEM_PLACEMENT", "system_flag")
    monkeypatch.setattr(P, "_bridge_transport", _bridge_transport(True))
    r = await P._ClaudeCodeBackend("m").generate_full("sys", "user", 100)
    assert r.text == "답"


async def test_a_bridge_that_does_not_confirm_the_placement_is_an_error(monkeypatch):
    monkeypatch.setenv("NEXUS_LLM_BRIDGE_SYSTEM_PLACEMENT", "system_flag")
    monkeypatch.setattr(P, "_bridge_transport", _bridge_transport(False))
    with pytest.raises(RuntimeError, match="system_placement"):
        await P._ClaudeCodeBackend("m").generate_full("sys", "user", 100)


async def test_without_the_setting_an_old_bridge_still_works(monkeypatch):
    monkeypatch.delenv("NEXUS_LLM_BRIDGE_SYSTEM_PLACEMENT", raising=False)
    monkeypatch.setattr(P, "_bridge_transport", _bridge_transport(False))
    r = await P._ClaudeCodeBackend("m").generate_full("sys", "user", 100)
    assert r.text == "답"
