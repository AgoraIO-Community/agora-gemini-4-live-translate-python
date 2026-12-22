"""
Agent

High-level API for managing Agora Conversational AI Agents.
"""
import logging
import os
from typing import Any, Dict, Optional

from agora_agent import AsyncAgora
from agora_agent.agentkit import Agent as AgoraAgent
from agora_agent.agentkit import GeminiLive
from agora_agent.agentkit.vendors.mllm import GeminiLiveModels

logger = logging.getLogger("uvicorn.error")

# v3 limits, checked before any request is sent.
MAX_CHANNEL_NAME_BYTES = 64
MAX_RTC_UID = 2147483647

# This quickstart is translate-only: every session uses gemini-4-live-translate.
TRANSLATE_MODEL = GeminiLiveModels.LIVE_4_TRANSLATE
DEFAULT_TRANSLATE_TO = "es"
# translate_to is a vendor allow-list, not a format. Codes outside it (es-ES, en-US,
# ja-JP, de-DE, ko-KR, es-MX, spa) close the socket mid-stream with an opaque 1007.
TRANSLATE_LANGUAGES = frozenset(
    ["es", "fr", "ja", "pt", "zh", "ko", "hi", "ar", "de", "pt-BR", "pt-PT", "zh-CN", "zh-Hans", "cmn"]
)


class Agent:
    """
    High-level wrapper for Agora Conversational AI Agent operations.
    
    Uses AgentSession for full lifecycle management (start/stop),
    which handles Token007 authentication automatically.
    """
    
    def __init__(self):
        self.app_id = os.getenv("AGORA_APP_ID")
        self.app_certificate = os.getenv("AGORA_APP_CERTIFICATE")

        self.google_api_key = os.getenv("GOOGLE_API_KEY")
        if not self.google_api_key:
            raise ValueError("GOOGLE_API_KEY is required for Gemini Live")

        if not self.app_id or not self.app_certificate:
            raise ValueError("AGORA_APP_ID and AGORA_APP_CERTIFICATE are required")

        # v3 platform client (https://agents.api.agora.io). The session adds the
        # agora-feature: gemini header for gemini-4-live-translate by itself.
        self.client = AsyncAgora(
            app_id=self.app_id,
            app_certificate=self.app_certificate,
        )

        # Track active sessions by agent_id
        self._sessions: Dict[str, Any] = {}

    async def start(
        self,
        channel_name: str,
        agent_uid: int,
        user_uid: int,
        model: Optional[str] = None,
        thinking_level: Optional[str] = None,
        translate_to: Optional[str] = None,
        echo_target_language: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Start a gemini-4-live-translate agent that translates the user's speech."""
        if not channel_name or not str(channel_name).strip():
            raise ValueError("channel_name is required and cannot be empty")
        if agent_uid <= 0:
            raise ValueError("agent_uid is required and cannot be empty")
        if user_uid <= 0:
            raise ValueError("user_uid is required and cannot be empty")
        if len(channel_name.encode("utf-8")) > MAX_CHANNEL_NAME_BYTES:
            raise ValueError(f"channel_name must be at most {MAX_CHANNEL_NAME_BYTES} bytes")
        if agent_uid > MAX_RTC_UID or user_uid > MAX_RTC_UID:
            raise ValueError(f"agent_uid and user_uid must be at most {MAX_RTC_UID}")

        # The model is fixed. A client may echo it back, but nothing else is accepted.
        if model is not None and model != TRANSLATE_MODEL:
            raise ValueError("Invalid model")
        # Live Translate has no thinking level; reject it rather than drop it silently.
        if thinking_level is not None:
            raise ValueError("thinking_level is not supported by gemini-4-live-translate")
        if translate_to is None:
            translate_to = DEFAULT_TRANSLATE_TO
        if translate_to not in TRANSLATE_LANGUAGES:
            raise ValueError(
                "translate_to must be one of: " + ", ".join(sorted(TRANSLATE_LANGUAGES))
            )
        if echo_target_language is not None and not isinstance(echo_target_language, bool):
            raise ValueError("echo_target_language must be a boolean")

        # gemini-4-live-translate is early access: the SDK starts an ephemeral v3
        # session and adds the agora-feature: gemini header from the model name
        # alone. Do not set url, voice, or headers here.
        # transcribe_agent/transcribe_user feed the client transcript panel: the user
        # transcript is the source speech and the agent transcript is the translation.
        #
        # No instructions, greeting, or tools are sent. The translate model
        # never speaks a greeting and ignores a prompt, and a translating session can
        # close with a Gemini 1007 on instructions, tools, or media_resolution.
        mllm = GeminiLive(
            api_key=self.google_api_key,
            model=TRANSLATE_MODEL,
            translate_to=translate_to,
            echo_target_language=bool(echo_target_language),
            transcribe_agent=True,
            transcribe_user=True,
        )

        # v3 always delivers transcripts, agent state, metrics and errors over
        # RTM, so there are no parameters or advanced_features to set.
        agora_agent = AgoraAgent(client=self.client).with_mllm(mllm)

        session = agora_agent.create_async_session(
            channel=channel_name,
            agent_uid=str(agent_uid),
            remote_uids=[str(user_uid)],
            max_duration=3600,  # seconds; matches the one-hour client token
            audio_scenario="chorus",  # web client -> ultra-low-latency chorus profile
        )

        logger.info(
            "Starting Agora agent channel=%s agent_uid=%s user_uid=%s",
            channel_name,
            agent_uid,
            user_uid,
        )

        try:
            agent_id = await session.start()
        except Exception:
            logger.exception(
                "Failed to start Agora agent channel=%s agent_uid=%s user_uid=%s",
                channel_name,
                agent_uid,
                user_uid,
            )
            raise

        # Save session for later stop
        self._sessions[agent_id] = session

        logger.info(
            "Started Agora agent agent_id=%s channel=%s agent_uid=%s user_uid=%s",
            agent_id,
            channel_name,
            agent_uid,
            user_uid,
        )
        
        return {
            "agent_id": agent_id,
            "channel_name": channel_name,
            "status": "started",
        }

    async def stop(self, agent_id: str) -> None:
        """Stop a session. Succeeds if it has already ended or is already stopping."""
        if not agent_id or not str(agent_id).strip():
            raise ValueError("agent_id is required and cannot be empty")

        session = self._sessions.pop(agent_id, None)
        try:
            if session:
                await session.stop()
            else:
                # Not started by this process, for example after a restart. The
                # v3 stop (sessions/{id}:stop) needs no agora-feature header,
                # and the SDK treats 404 / 409 TaskNotRunning as already stopped.
                await self.client.stop_agent(agent_id)
        except Exception:
            # The agent may still be running. Keep the session so the caller can retry.
            if session:
                self._sessions[agent_id] = session
            logger.exception("Failed to stop Agora agent agent_id=%s", agent_id)
            raise
        logger.info("Stopped Agora agent agent_id=%s", agent_id)
