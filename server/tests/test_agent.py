"""Gemini preview agent wiring and lifecycle tests (no cloud requests)."""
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


def _capture_start(monkeypatch, agent_module, **start_kwargs):
    """Run Agent.start with a fake session and return the resolved mllm dict + agent kwargs."""
    captured = {}

    class FakeSession:
        async def start(self):
            return "test-agent-id"

        async def stop(self):
            captured["stopped"] = True

    def fake_create_async_session(self, **kwargs):
        captured["mllm"] = self._mllm
        captured["greeting"] = self._greeting
        captured["channel"] = kwargs.get("channel")
        captured["remote_uids"] = kwargs.get("remote_uids")
        return FakeSession()

    from agora_agent.agentkit import Agent as AgoraAgent
    monkeypatch.setattr(AgoraAgent, "create_async_session", fake_create_async_session)
    instance = agent_module.Agent()
    result = asyncio.run(instance.start(**start_kwargs))
    return instance, result, captured


def test_start_wires_translate_model_and_returns_shape(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    instance, result, captured = _capture_start(
        monkeypatch, agent, channel_name="ch", agent_uid=111, user_uid=222
    )
    assert result == {"agent_id": "test-agent-id", "channel_name": "ch", "status": "started"}
    mllm = captured["mllm"]
    params = mllm["params"]
    assert mllm["vendor"] == "gemini"
    assert params["model"] == "gemini-4-live-translate"
    assert params["translate_to"] == "es"
    assert params["echo_target_language"] is False
    assert mllm["api_key"] == fake_env["GOOGLE_API_KEY"]
    assert "api_key" not in params
    # The translate model ignores a prompt and never speaks a greeting, so neither is sent.
    for absent in ("instructions", "thinking_level", "tools", "media_resolution"):
        assert absent not in params
    assert "greeting_message" not in mllm
    assert not captured["greeting"]
    assert captured["channel"] == "ch"
    assert captured["remote_uids"] == ["222"]


@pytest.mark.parametrize("echo,expected", [(None, False), (False, False), (True, True)])
def test_echo_target_language(fake_env, monkeypatch, echo, expected):
    agent = _fresh_agent_module()
    _, _, captured = _capture_start(
        monkeypatch, agent, channel_name="ch", agent_uid=1, user_uid=2,
        translate_to="pt-BR", echo_target_language=echo,
    )
    params = captured["mllm"]["params"]
    assert params["translate_to"] == "pt-BR"
    assert params["echo_target_language"] is expected


def test_explicit_translate_model_is_accepted(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    _, _, captured = _capture_start(
        monkeypatch, agent, channel_name="ch", agent_uid=1, user_uid=2, model="gemini-4-live-translate"
    )
    assert captured["mllm"]["params"]["model"] == "gemini-4-live-translate"


@pytest.mark.parametrize("model", ["gemini-4-live", "models/gemini-3.8-live", "unknown", ""])
def test_other_models_are_rejected(fake_env, model):
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="Invalid model"):
        asyncio.run(agent.Agent().start(channel_name="c", agent_uid=1, user_uid=2, model=model))


@pytest.mark.parametrize("level", ["low", "medium", "high", "", "max"])
def test_thinking_level_is_rejected(fake_env, level):
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="thinking_level is not supported by gemini-4-live-translate"):
        asyncio.run(agent.Agent().start(channel_name="c", agent_uid=1, user_uid=2, thinking_level=level))


def test_translate_model_matches_sdk():
    from agora_agent.agentkit.vendors.mllm import GEMINI_EAP_MLLM_MODELS
    agent = _fresh_agent_module()
    assert agent.TRANSLATE_MODEL == "gemini-4-live-translate"
    assert agent.TRANSLATE_MODEL in set(GEMINI_EAP_MLLM_MODELS)


def test_start_validates_arguments(fake_env):
    agent = _fresh_agent_module()
    instance = agent.Agent()
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="", agent_uid=1, user_uid=2))
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="c", agent_uid=0, user_uid=2))
    with pytest.raises(ValueError, match="echo_target_language"):
        asyncio.run(instance.start(channel_name="c", agent_uid=1, user_uid=2, echo_target_language="yes"))


@pytest.mark.parametrize("bad", ["", "es-ES", "en-US", "ja-JP", "de-DE", "ko-KR", "es-MX", "spa", "xx"])
def test_rejects_unlisted_translate_to(fake_env, bad):
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="translate_to"):
        asyncio.run(agent.Agent().start(channel_name="c", agent_uid=1, user_uid=2, translate_to=bad))


@pytest.mark.parametrize("code", ["es", "fr", "ja", "pt", "zh", "ko", "hi", "ar", "de", "pt-BR", "pt-PT", "zh-CN", "zh-Hans", "cmn"])
def test_accepts_allow_listed_codes(fake_env, monkeypatch, code):
    agent = _fresh_agent_module()
    _, _, captured = _capture_start(
        monkeypatch, agent, channel_name="c", agent_uid=1, user_uid=2, translate_to=code
    )
    assert captured["mllm"]["params"]["translate_to"] == code


def test_routes_to_eap_host_without_hand_rolled_url(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    _, _, captured = _capture_start(monkeypatch, agent, channel_name="c", agent_uid=1, user_uid=2)
    # The SDK supplies the GA url default; the recipe sets neither url nor headers.
    assert captured["mllm"]["url"] == "https://generativelanguage.googleapis.com"
    import inspect
    assert "agora-feature" not in inspect.getsource(agent)


def test_stop_uses_active_session_then_preview_fallback(fake_env, monkeypatch):
    agent = _fresh_agent_module()

    class FakeSession:
        stopped = False

        async def start(self):
            return "agent-xyz"

        async def stop(self):
            self.stopped = True

    session = FakeSession()
    from agora_agent.agentkit import Agent as AgoraAgent
    monkeypatch.setattr(AgoraAgent, "create_async_session", lambda self, **k: session)
    instance = agent.Agent()
    fallback_calls = []
    preview_features = []

    class FakePreviewAgents:
        async def stop(self, app_id, agent_id, request_options):
            fallback_calls.append((app_id, agent_id, request_options))

    def fake_create_preview_session_clients(client, features):
        preview_features.append(list(features))
        return FakePreviewAgents(), None

    monkeypatch.setattr(agent, "create_preview_session_clients",
        fake_create_preview_session_clients)
    monkeypatch.setattr(agent, "generate_convo_ai_token", lambda **kwargs: "fake-token")

    asyncio.run(instance.start(channel_name="ch", agent_uid=111, user_uid=222))
    asyncio.run(instance.stop("agent-xyz"))
    assert session.stopped is True
    assert fallback_calls == []

    asyncio.run(instance.stop("unknown-id"))
    assert preview_features == [["gemini"]]
    assert fallback_calls == [(
        fake_env["AGORA_APP_ID"],
        "unknown-id",
        {"additional_headers": {"Authorization": "agora token=fake-token"}},
    )]


def _join_body(monkeypatch, agent_module, **start_kwargs):
    """Run the real SDK session against a recording transport; return the /join body."""
    from agora_agent import Area, AsyncAgora

    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json={"agent_id": "a1"})

    instance = agent_module.Agent()
    instance.client = AsyncAgora(
        area=Area.US,
        app_id="0" * 32,
        app_certificate="1" * 32,
        httpx_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
    )
    asyncio.run(instance.start(**start_kwargs))
    assert len(requests) == 1
    return json.loads(requests[0].content)


TRANSCRIBE = {"transcribe_agent": True, "transcribe_user": True}

PROPERTY_KEYS = [
    "advanced_features", "agent_rtc_uid", "channel", "mllm",
    "parameters", "remote_rtc_uids", "token",
]


def test_join_body_matches_the_ga_gemini_body(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    body = _join_body(
        monkeypatch, agent, channel_name="ch", agent_uid=1, user_uid=2,
        translate_to="es", echo_target_language=True,
    )
    props = body["properties"]
    assert sorted(props) == PROPERTY_KEYS
    for absent in ("asr", "llm", "tts", "idle_timeout", "enable_string_uid", "greeting", "turn_detection"):
        assert absent not in props
    # MLLM is on via advanced_features.enable_mllm, never mllm.enable: with
    # mllm.enable in the body RTM message.metrics (ttfb) never arrive.
    assert props["advanced_features"] == {"enable_mllm": True, "enable_rtm": True}
    assert props["parameters"] == {
        "audio_scenario": "default",
        "data_channel": "rtm",
        "enable_error_message": True,
        "enable_metrics": True,
    }
    assert sorted(props["mllm"]) == ["api_key", "params", "url", "vendor"]
    assert props["mllm"]["vendor"] == "gemini"
    assert props["mllm"]["url"] == "https://generativelanguage.googleapis.com"
    assert props["mllm"]["params"] == {
        "model": "gemini-4-live-translate",
        "voice": "Puck",
        "translate_to": "es",
        "echo_target_language": True,
        **TRANSCRIBE,
    }
