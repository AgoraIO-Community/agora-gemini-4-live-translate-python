# Gemini 4 Live Translate Agent Config

Read this when changing the Python demo's model or session options.

`server/src/agent.py` reads only `AGORA_APP_ID`, `AGORA_APP_CERTIFICATE`, and
`GOOGLE_API_KEY` from `server/.env.local`. It constructs `AsyncAgora` and an
`AgoraAgent` with one `GeminiLive` provider. The model is always
`gemini-4-live-translate` (`GeminiLiveModels.LIVE_4_TRANSLATE`). It is early access: the SDK starts an
ephemeral v3 session and adds the `agora-feature: gemini` header; do not set url, voice, or headers in the recipe.

- `translate_to` (default `es`, vendor allow-list in `TRANSLATE_LANGUAGES`) and `echo_target_language` (default false). Instructions, tools, and `media_resolution` are dropped by the extension while translating. The recipe sends no prompt, greeting, or tools, and rejects a thinking level with a 400: the translate model ignores a prompt and never speaks a greeting.

The v3 body is `agent {pipeline {mode: realtime, mllm {vendor: gemini, model: gemini-4-live-translate, credential {mode: byok, fields {api_key}}, params {voice: Puck, translate_to, echo_target_language, transcribe_agent, transcribe_user}}}}` (no `instructions` or `greeting`), `transport {type: rtc, channel, uid, subscribe_uids, token, audio_scenario: chorus}` and `lifecycle {max_duration_ms: 3600000}`, sent to `POST /v1/projects/{appid}/sessions/ephemeral` on `https://agents.api.agora.io` with `agora-feature: gemini` (added by the SDK). `asr`, `llm` and `tts` are absent. v3 always delivers transcripts, state, metrics and errors over RTM, so there are no `parameters` or
`advanced_features`; `mllm.params.transcribe_agent`/`transcribe_user` feed the web transcript panel.
Session options bind the agent UID and requester UID to one RTC channel with `max_duration=3600`
(seconds), matching the one-hour client token. The service stores active sessions for stop calls and
falls back to `client.stop_agent(agent_id)` (`sessions/{id}:stop`) for unknown IDs; 404 and 409
`TaskNotRunning` count as already stopped.

Verify with `(cd server && venv/bin/python3 -m pip install -r requirements-dev.txt && venv/bin/python3 -m pytest tests)`.
A live check should start an agent, confirm its session status is
`running`, and stop it in a `finally` block.
