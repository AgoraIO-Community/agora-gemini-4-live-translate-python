"""
Agent

High-level API for managing Agora Conversational AI Agents.
"""
import logging
import os
import time
from typing import Any, Dict, Optional

from agora_agent import Area, AsyncAgora
from agora_agent.agentkit import Agent as AgoraAgent
from agora_agent.agentkit import GeminiLive
from agora_agent.agentkit.preview import PreviewFeatures, create_preview_session_clients
from agora_agent.agentkit.vendors.mllm import GeminiLiveModels
from agora_agent.agentkit.token import generate_convo_ai_token
from agora_agent.core.api_error import ApiError

logger = logging.getLogger("uvicorn.error")

# This quickstart is translate-only: every session uses gemini-4-live-translate.
# For the conversational model (gemini-4-live), see agora-gemini-4-live-python.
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
            raise ValueError("GOOGLE_API_KEY is required for the Gemini preview providers")

        if not self.app_id or not self.app_certificate:
            raise ValueError("AGORA_APP_ID and AGORA_APP_CERTIFICATE are required")

        # The session detects the Gemini MLLM and pins its preview route and gate.
        self.client = AsyncAgora(
            area=Area.US,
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
        output_audio_codec: Optional[str] = None,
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

        # gemini-4-live-translate uses the GA Gemini Live path: the SDK sends the same
        # body as models/gemini-3.8-live (advanced_features.enable_mllm and no
        # mllm.enable, the https Developer API url, the default voice and audio
        # scenario) and picks the EAP host and its feature-gate header from
        # the model name alone. Do not set url, voice, or headers here.
        # transcribe_agent/transcribe_user feed the client transcript panel: the user
        # transcript is the source speech and the agent transcript is the translation.
        #
        # No instructions, greeting, or tools are sent. Live-tested on the EAP host:
        # the translate model never speaks a greeting and ignores a prompt, and the SDK
        # preview guide warns that a translating session can close with a Gemini 1007
        # on instructions, tools, or media_resolution.
        mllm = GeminiLive(
            api_key=self.google_api_key,
            model=TRANSLATE_MODEL,
            translate_to=translate_to,
            echo_target_language=bool(echo_target_language),
            transcribe_agent=True,
            transcribe_user=True,
        )

        # RTM + metrics/errors, same as the original recipe: the web client logs in
        # to RTM (Agora toolkit) and renders transcripts, agent state, latency
        # metrics, and errors from RTM messages.
        parameters: Dict[str, Any] = {
            "data_channel": "rtm",
            "enable_error_message": True,
            "enable_metrics": True,
        }
        if isinstance(output_audio_codec, str) and output_audio_codec.strip():
            # Opt-in only: the web client does not send this.
            parameters["output_audio_codec"] = output_audio_codec.strip()

        agora_agent = AgoraAgent(
            client=self.client,
            advanced_features={"enable_rtm": True},
            parameters=parameters,
        )

        agora_agent = agora_agent.with_mllm(mllm)

        session = agora_agent.create_async_session(
            channel=channel_name,
            agent_uid=str(agent_uid),
            remote_uids=[str(user_uid)],
            expires_in=3600,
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
        """Stop a running agent. Falls back to the stateless client path."""
        if not agent_id or not str(agent_id).strip():
            raise ValueError("agent_id is required and cannot be empty")

        session = self._sessions.pop(agent_id, None)
        if session:
            try:
                await session.stop()
                logger.info("Stopped Agora agent from active session agent_id=%s", agent_id)
                return
            except Exception:
                # Fall back to the stateless SDK path if the in-memory session is stale.
                logger.warning(
                    "Failed to stop Agora agent from active session; falling back to client.stop_agent agent_id=%s",
                    agent_id,
                    exc_info=True,
                )

        # A stateless stop still needs Gemini's preview host and feature gate.
        preview_agents, _ = create_preview_session_clients(
            self.client, [PreviewFeatures.GEMINI]
        )
        token = generate_convo_ai_token(
            app_id=self.app_id,
            app_certificate=self.app_certificate,
            channel_name="stop",
            uid=0,
        )
        try:
            await preview_agents.stop(
                self.app_id,
                agent_id,
                request_options={"additional_headers": {"Authorization": f"agora token={token}"}},
            )
        except ApiError as exc:
            if exc.status_code != 404:
                raise
