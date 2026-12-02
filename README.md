# agora-gemini-4-live-translate-python

Speak and hear it translated. This quickstart pairs a Next.js voice client with a FastAPI backend and the Agora Python Agent SDK to run **live speech translation** with Gemini 4 Live Translate (`gemini-4-live-translate`). You talk in your own language, and the agent speaks your words back in the target language you picked. The page shows two transcripts: **Source** (what you said) and **Translation** (what the agent said).

One `GeminiLive` provider handles audio in and translated audio out end to end; there is no separate STT, LLM, or TTS stage. The agent does not chat or answer questions; it only translates.

Looking for a voice assistant you can talk to? See the conversational quickstart, [agora-gemini-4-live-python](https://github.com/AgoraIO-Conversational-AI/agora-gemini-4-live-python) (`gemini-4-live`).

## EAP only

`gemini-4-live-translate` is an early-access (EAP) model. It runs only on the Agora EAP host behind the `agora-feature: gemini` header, and your Agora and Google accounts must be enabled for the EAP. The SDK picks the EAP host and adds that header from the model name, so this recipe never sets a URL, voice, or header itself.

## Parameters

The browser sends `POST /api/startAgent`, which Next rewrites to FastAPI `POST /startAgent`:

```json
{ "channelName": "...", "rtcUid": 123, "userUid": 456, "translateTo": "es", "echoTargetLanguage": false }
```

| Field | Default | Meaning |
| --- | --- | --- |
| `translateTo` | `es` | Target language, sent as `mllm.params.translate_to`. It must be on the vendor allow-list: `es fr ja pt zh ko hi ar de pt-BR pt-PT zh-CN zh-Hans cmn`. |
| `echoTargetLanguage` | `false` | When true, the agent also speaks input that is already in the target language. Sent as `mllm.params.echo_target_language`. |
| `model` | `gemini-4-live-translate` | Optional. The model is fixed, so any other value gets a 400 `Invalid model`. |

The backend returns 400 when:

- `translateTo` is not on the allow-list. Codes such as `es-ES`, `en-US`, `ja-JP`, `de-DE`, `ko-KR`, `es-MX`, and `spa` would otherwise close the session mid-stream with an opaque Gemini `1007`.
- `thinkingLevel` is present. The response is `thinking_level is not supported by gemini-4-live-translate`.
- `model` is anything other than `gemini-4-live-translate`.

No system prompt, greeting, or tools are sent. The translate model ignores a prompt and never speaks a greeting (live-tested on the EAP host), and the SDK preview guide warns that a translating session can close with a `1007` on `instructions`, `tools`, or `media_resolution`. The agent stays silent until you speak.

## Requirements

- Python 3.10+, Bun, and Node.js 22+.
- An Agora App ID and App Certificate, and a Google API key with Gemini Live EAP access.
- A local checkout of `agora-agents-python` on branch `preview-gemini-eap` (temporary, see below).

## Run locally

From this folder:

```bash
export AGORA_AGENTS_SDK_PATH=/path/to/agora-agents-python   # branch preview-gemini-eap
bun run setup   # creates server/venv and installs the SDK editable from that path
# Fill AGORA_APP_ID, AGORA_APP_CERTIFICATE, and GOOGLE_API_KEY in server/.env.local
# (or run: agora project env write server/.env.local).
bun run dev:parallel
```

FastAPI listens on `http://localhost:8110`. Next.js chooses an available frontend port, so open the Local URL it prints. Pick a target language, optionally turn on the echo toggle, press **Start Translating**, and speak.

**Temporary SDK install.** `gemini-4-live-translate` support lives in the unpublished `preview-gemini-eap` branch of `agora-agents-python`. Until it is published, install it editable into `server/venv`: `AGORA_AGENTS_SDK_PATH=/path/to/agora-agents-python bash server/scripts/setup_venv.sh`, or `server/venv/bin/python3 -m pip install -e /path/to/agora-agents-python`. When the SDK ships, replace this with a pinned `agora-agents` release in `server/requirements.txt` and `pyproject.toml`.

## `/join` body

The SDK builds the GA Gemini Live body (the same body as `models/gemini-3.8-live`):

- `properties`: `advanced_features {enable_mllm, enable_rtm}`, `agent_rtc_uid`, `channel`, `mllm`, `parameters {audio_scenario: "default", data_channel: "rtm", enable_metrics, enable_error_message}`, `remote_rtc_uids`, and `token`.
- `mllm`: `vendor`, `url`, `api_key`, and `params {model, voice, translate_to, echo_target_language, transcribe_agent, transcribe_user}`.

`asr`, `llm`, `tts`, `greeting_message`, and `mllm.enable` never appear. RTM, the transcribe flags, and the metrics/error flags are kept, because the web UI reads transcripts, agent state, latency metrics, and errors over RTM. Model and session settings live in `server/src/agent.py`.

## Verify

```bash
cd server && venv/bin/python3 -m pytest tests
cd ..
bun run verify          # doctor, API contract check, web build
bun run verify:local:fastapi
bun run verify:web:proxy
(cd web && bun test && bunx tsc --noEmit)
```

These checks run without cloud credentials. For a real session, start the app with valid EAP credentials, confirm the agent reaches `RUNNING`, speak, and check that the translation plays and both transcripts fill in.

## Deploy

Deploy `web/` and `server/` separately. Set `AGENT_BACKEND_URL` in the Next.js deployment to the public FastAPI backend URL. Keep `AGORA_APP_CERTIFICATE` and `GOOGLE_API_KEY` on the server.

See [ARCHITECTURE.md](./ARCHITECTURE.md), [AGENTS.md](./AGENTS.md), and the [recipe contract](./docs/ai/RECIPE.md) for the request flow and extension points. Licensed under [MIT](./LICENSE).
