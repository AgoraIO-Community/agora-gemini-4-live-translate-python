# Gemini 4 Live Translate Agent Config

Read this when changing the Python demo's model or session options.

`server/src/agent.py` reads only `AGORA_APP_ID`, `AGORA_APP_CERTIFICATE`, and
`GOOGLE_API_KEY` from `server/.env.local`. It constructs `AsyncAgora` and an
`AgoraAgent` with one `GeminiLive` provider. The model is always
`gemini-4-live-translate` (`GeminiLiveModels.LIVE_4_TRANSLATE`). It follows the GA
Gemini Live path: the SDK sends its GA Gemini Live body (`advanced_features.enable_mllm` with no `mllm.enable`, url
`https://generativelanguage.googleapis.com`, voice `Puck`, `parameters.audio_scenario: "default"`)
and routes the session for this model automatically; do not set url, voice, or headers in the recipe.

- `translate_to` (default `es`, vendor allow-list in `TRANSLATE_LANGUAGES`) and `echo_target_language` (default false). Instructions, tools, and `media_resolution` are dropped by the extension while translating. The recipe sends no prompt, greeting, or tools, and rejects a thinking level with a 400: the translate model ignores a prompt and never speaks a greeting.

The SDK's GA Gemini Live body is sent, plus RTM (`advanced_features.enable_rtm`, merged with the SDK's `enable_mllm`,
`parameters.data_channel="rtm"`) plus `mllm.params.transcribe_agent`/`transcribe_user`
and `parameters.enable_metrics`/`enable_error_message`, matching the original recipe, for the web
transcript, latency, and error panels, plus `translate_to` and `echo_target_language`. No turn detection, failure message,
tools, idle timeout, or string-uid keys are sent. `asr`, `llm`, and `tts` never appear. Session
options bind the agent UID and requester UID to one RTC channel with a one-hour token. The service stores active sessions
for stop calls and has a stateless fallback when needed.

Verify with `(cd server && venv/bin/python3 -m pip install -r requirements-dev.txt && venv/bin/python3 -m pytest tests)`.
A live check should start an agent, confirm its session `get_info().status` is
`RUNNING`, and stop it in a `finally` block.
