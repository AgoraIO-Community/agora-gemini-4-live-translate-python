# agora-gemini-4-live-translate-python

Speak and hear it translated. This quickstart pairs a Next.js voice client with a FastAPI backend and the Agora Python Agent SDK to run **live speech translation** with Gemini 4 Live Translate (`gemini-4-live-translate`). You talk in your own language, and the agent speaks your words back in the target language you picked. The page shows two transcripts: **Source** (what you said) and **Translation** (what the agent said).

One `GeminiLive` provider handles audio in and translated audio out end to end; there is no separate STT, LLM, or TTS stage. The agent does not chat or answer questions; it only translates.

Looking for a voice assistant you can talk to? See the conversational quickstart, [agora-gemini-mllm-python](https://github.com/AgoraIO-Community/agora-gemini-mllm-python) (`gemini-4-live`).

## How it works

The SDK handles routing for `gemini-4-live-translate` automatically, so this recipe never sets a URL, voice, or header itself.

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

No system prompt, greeting, or tools are sent. The translate model ignores a prompt and never speaks a greeting, and a translating session can close with a `1007` on `instructions`, `tools`, or `media_resolution`. The agent stays silent until you speak.

## Requirements

- Python 3.10+, [Bun](https://bun.sh), and Node.js 22+.
- An Agora project with an App ID and App Certificate ([Agora Console](https://console.agora.io)), with Conversational AI enabled.
- A Google API key with access to Gemini Live.

## Run locally

From this folder:

```bash
bun run setup   # creates server/venv, installs agora-agents==2.16.0 from PyPI, copies server/.env.example to server/.env.local
```

Fill in `server/.env.local` (the Agora CLI can write the Agora values for you: `agora project env write server/.env.local`):

| Variable | Where | Meaning |
| --- | --- | --- |
| `AGORA_APP_ID` | `server/.env.local` | Agora App ID |
| `AGORA_APP_CERTIFICATE` | `server/.env.local` | Agora App Certificate (server only) |
| `GOOGLE_API_KEY` | `server/.env.local` | Google API key for Gemini Live (server only) |
| `AGENT_BACKEND_URL` | `web/.env.local` (see `web/.env.local.example`) | Where Next.js rewrites `/api/*`. There is no default: when unset, Next.js registers no rewrites and `/api/*` returns 404. `bun run dev` sets it to `http://localhost:8000` and `bun run dev:parallel` sets it to `http://localhost:8110`; set it yourself only when running Next.js another way. |

Then start both processes:

```bash
bun run dev            # FastAPI on http://localhost:8000, Next.js with AGENT_BACKEND_URL=http://localhost:8000
bun run dev:parallel   # FastAPI on http://localhost:8110, Next.js with AGENT_BACKEND_URL=http://localhost:8110
```

Use `bun run dev:parallel` when port 8000 is already taken (for example by another recipe). Next.js chooses an available frontend port, so open the Local URL it prints. Pick a target language, optionally turn on the echo toggle, press **Start Translating**, and speak.

The backend depends on the published [`agora-agents`](https://pypi.org/project/agora-agents/) package, pinned to `2.16.0` in `server/requirements.txt` and `pyproject.toml`.

## `/join` body

The SDK builds the Gemini Live body:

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

These checks run without cloud credentials. For a real session, start the app with valid credentials, confirm the agent reaches `RUNNING`, speak, and check that the translation plays and both transcripts fill in.

## Deploy

Deploy `web/` and `server/` separately. Set `AGENT_BACKEND_URL` in the Next.js deployment to the public FastAPI backend URL. Keep `AGORA_APP_CERTIFICATE` and `GOOGLE_API_KEY` on the server.

See [ARCHITECTURE.md](./ARCHITECTURE.md), [AGENTS.md](./AGENTS.md), and the [recipe contract](./docs/ai/RECIPE.md) for the request flow and extension points. Licensed under [MIT](./LICENSE).
