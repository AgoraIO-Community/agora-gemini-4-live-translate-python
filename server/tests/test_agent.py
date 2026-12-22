"""Gemini Live Translate wiring and lifecycle tests against a mocked v3 Platform API (no cloud requests)."""
import asyncio
import json
import sys

import httpx

import pytest


def _fresh_agent_module():
    sys.modules.pop("agent", None)
    import agent
    return agent


@pytest.mark.parametrize("missing", ["AGORA_APP_ID", "AGORA_APP_CERTIFICATE", "GOOGLE_API_KEY"])
def test_agent_requires_env(fake_env, monkeypatch, missing):
    monkeypatch.delenv(missing, raising=False)
    agent = _fresh_agent_module()
    with pytest.raises(ValueError):
        agent.Agent()


def test_agent_constructs_with_full_env(fake_env):
    agent = _fresh_agent_module()
    instance = agent.Agent()
    assert instance.app_id == fake_env["AGORA_APP_ID"]
    assert instance.client is not None


APP_ID = "0123456789abcdef0123456789abcdef"
EPHEMERAL_URL = f"https://agents.api.agora.io/v1/projects/{APP_ID}/sessions/ephemeral"
TRANSCRIBE = {"transcribe_agent": True, "transcribe_user": True}


def _mock_platform(monkeypatch, stop_status=200, stop_body=None):
    """Answer the SDK's v3 Platform API requests; record (method, url, headers, body)."""
    requests = []

    async def send(self, request, **kwargs):
        requests.append((request.method, str(request.url), dict(request.headers), json.loads(request.content or "{}")))
        if str(request.url).endswith(":stop"):
            body = stop_body if stop_body is not None else {
                "agent_session_id": "session-id", "status": "stopping", "create_ts": 1, "stop_ts": None, "failure": None
            }
            return httpx.Response(stop_status, json=body, request=request)
        return httpx.Response(200, json={"agent_session_id": "session-id", "create_ts": 1, "status": "running"}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    return requests


def _start(monkeypatch, agent_module, **start_kwargs):
    """Start through the real SDK session; return (result, method, url, headers, body)."""
    requests = _mock_platform(monkeypatch)
    kwargs = {"channel_name": "ch", "agent_uid": 1, "user_uid": 2, **start_kwargs}
    result = asyncio.run(agent_module.Agent().start(**kwargs))
    assert len(requests) == 1
    return (result, *requests[0])


def _mllm(monkeypatch, agent_module, **start_kwargs):
    return _start(monkeypatch, agent_module, **start_kwargs)[4]["agent"]["pipeline"]["mllm"]


def test_start_sends_translate_ephemeral_session(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    result, method, url, headers, body = _start(
        monkeypatch, agent, channel_name="ch", agent_uid=111, user_uid=222,
        translate_to="es", echo_target_language=True,
    )
    assert result == {"agent_id": "session-id", "channel_name": "ch", "status": "started"}
    # Early access: an ephemeral v3 session; the SDK adds the gemini feature header.
    assert (method, url) == ("POST", EPHEMERAL_URL)
    assert headers["agora-feature"] == "gemini"

    assert sorted(body) == ["agent", "lifecycle", "transport"]
    config = body["agent"]
    # The translate model ignores a prompt and never speaks a greeting, so neither is sent.
    assert {"instructions", "greeting", "advanced_features", "parameters"}.isdisjoint(config)
    pipeline = config["pipeline"]
    assert pipeline["mode"] == "realtime"
    assert {"asr", "llm", "tts", "turn_detection"}.isdisjoint(pipeline)
    mllm = pipeline["mllm"]
    assert mllm["vendor"] == "gemini"
    assert mllm["model"] == "gemini-4-live-translate"
    assert mllm["credential"] == {"mode": "byok", "fields": {"api_key": fake_env["GOOGLE_API_KEY"]}}
    assert mllm["params"] == {"voice": "Puck", "translate_to": "es", "echo_target_language": True, **TRANSCRIBE}
    for absent in ("api_key", "greeting_message", "enable", "url"):
        assert absent not in mllm

    assert body["transport"]["type"] == "rtc"
    assert body["transport"]["channel"] == "ch"
    assert body["transport"]["uid"] == "111"
    assert body["transport"]["subscribe_uids"] == ["222"]
    assert body["transport"]["token"]
    assert body["transport"]["audio_scenario"] == "chorus"
    assert body["lifecycle"] == {"max_duration_ms": 3_600_000}


def test_defaults_to_spanish_without_echo(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    params = _mllm(monkeypatch, agent)["params"]
    assert params["translate_to"] == "es"
    assert params["echo_target_language"] is False
    for absent in ("instructions", "thinking_level", "tools", "media_resolution"):
        assert absent not in params


@pytest.mark.parametrize("echo,expected", [(None, False), (False, False), (True, True)])
def test_echo_target_language(fake_env, monkeypatch, echo, expected):
    agent = _fresh_agent_module()
    params = _mllm(monkeypatch, agent, translate_to="pt-BR", echo_target_language=echo)["params"]
    assert params["translate_to"] == "pt-BR"
    assert params["echo_target_language"] is expected


def test_explicit_translate_model_is_accepted(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    assert _mllm(monkeypatch, agent, model="gemini-4-live-translate")["model"] == "gemini-4-live-translate"


@pytest.mark.parametrize("model", ["not-a-real-model", "models/gemini-3.8-live", "unknown", ""])
def test_invalid_models_are_rejected(fake_env, model):
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="Invalid model"):
        asyncio.run(agent.Agent().start(channel_name="c", agent_uid=1, user_uid=2, model=model))


@pytest.mark.parametrize("level", ["low", "medium", "high", "", "max"])
def test_thinking_level_is_rejected(fake_env, level):
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="thinking_level is not supported by gemini-4-live-translate"):
        asyncio.run(agent.Agent().start(channel_name="c", agent_uid=1, user_uid=2, thinking_level=level))


def test_translate_model_matches_sdk():
    from agora_agent.agentkit.vendors.mllm import GeminiLiveModels
    agent = _fresh_agent_module()
    assert agent.TRANSLATE_MODEL == "gemini-4-live-translate" == GeminiLiveModels.LIVE_4_TRANSLATE


def test_start_validates_arguments(fake_env):
    agent = _fresh_agent_module()
    instance = agent.Agent()
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="", agent_uid=1, user_uid=2))
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="c", agent_uid=0, user_uid=2))
    with pytest.raises(ValueError, match="echo_target_language"):
        asyncio.run(instance.start(channel_name="c", agent_uid=1, user_uid=2, echo_target_language="yes"))


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"channel_name": "x" * 65}, "channel_name"),
        ({"channel_name": "é" * 33}, "channel_name"),
        ({"agent_uid": 2**31}, "at most"),
        ({"user_uid": 2**31}, "at most"),
    ],
)
def test_start_enforces_v3_limits(fake_env, monkeypatch, kwargs, match):
    agent = _fresh_agent_module()
    requests = _mock_platform(monkeypatch)
    with pytest.raises(ValueError, match=match):
        asyncio.run(agent.Agent().start(**{"channel_name": "c", "agent_uid": 1, "user_uid": 2, **kwargs}))
    assert requests == []


@pytest.mark.parametrize("bad", ["", "es-ES", "en-US", "ja-JP", "de-DE", "ko-KR", "es-MX", "spa", "xx"])
def test_rejects_unlisted_translate_to(fake_env, bad):
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="translate_to"):
        asyncio.run(agent.Agent().start(channel_name="c", agent_uid=1, user_uid=2, translate_to=bad))


@pytest.mark.parametrize("code", ["es", "fr", "ja", "pt", "zh", "ko", "hi", "ar", "de", "pt-BR", "pt-PT", "zh-CN", "zh-Hans", "cmn"])
def test_accepts_allow_listed_codes(fake_env, monkeypatch, code):
    agent = _fresh_agent_module()
    assert _mllm(monkeypatch, agent, translate_to=code)["params"]["translate_to"] == code


def test_recipe_sets_no_hosts_or_headers():
    import inspect
    agent = _fresh_agent_module()
    source = inspect.getsource(agent)
    for absent in ("agora-feature\"", "Area", "preview", "create_preview_session_clients", "url="):
        assert absent not in source


def test_stop_uses_active_session(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    requests = _mock_platform(monkeypatch)
    instance = agent.Agent()
    asyncio.run(instance.start(channel_name="ch", agent_uid=1, user_uid=2))
    asyncio.run(instance.stop("session-id"))
    method, url, _, _ = requests[-1]
    assert (method, url) == ("POST", f"https://agents.api.agora.io/v1/projects/{APP_ID}/sessions/session-id:stop")
    assert instance._sessions == {}


def test_stop_unknown_id_uses_client_stop(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    requests = _mock_platform(monkeypatch)
    asyncio.run(agent.Agent().stop("other-id"))
    assert [(m, u) for m, u, _, _ in requests] == [
        ("POST", f"https://agents.api.agora.io/v1/projects/{APP_ID}/sessions/other-id:stop")
    ]


@pytest.mark.parametrize("status,reason", [(409, "TaskNotRunning"), (404, "TaskNotFound")])
def test_stop_treats_already_stopped_as_success(fake_env, monkeypatch, status, reason):
    agent = _fresh_agent_module()
    _mock_platform(monkeypatch, stop_status=status, stop_body={"reason": reason, "message": "done"})
    asyncio.run(agent.Agent().stop("gone-id"))


def test_stop_failure_keeps_session_for_retry(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    _mock_platform(monkeypatch)
    instance = agent.Agent()
    asyncio.run(instance.start(channel_name="ch", agent_uid=1, user_uid=2))
    _mock_platform(monkeypatch, stop_status=500, stop_body={"reason": "Internal", "message": "boom"})
    with pytest.raises(Exception):
        asyncio.run(instance.stop("session-id"))
    assert "session-id" in instance._sessions
