# agora-gemini-4-live-translate-python

Live speech-to-speech translation with Gemini 4 Live Translate (`gemini-4-live-translate`). A Next.js voice client talks to a FastAPI backend that starts an agent with the Agora Python Agent SDK v3 (`agora-agents==3.0.0b1`) on the Conversational AI v3 platform (`https://agents.api.agora.io`). The v2 version is on the [`v2` branch](https://github.com/AgoraIO-Community/agora-gemini-4-live-translate-python/tree/v2). You speak in your language and hear the translation in the target language you picked.

## Requirements

- Python 3.10+, [Bun](https://bun.sh), and Node.js 22+
- An Agora project with an App ID and App Certificate ([Agora Console](https://console.agora.io)), with Conversational AI enabled
- A Google API key with access to Gemini Live

## Run locally

From this folder:

```bash
bun run setup
```

This creates `server/venv`, installs the backend and web dependencies, and copies `server/.env.example` to `server/.env.local`. Fill in the values below (the Agora CLI can write the Agora ones: `agora project env write server/.env.local`).

| Variable | File | Description |
| --- | --- | --- |
| `AGORA_APP_ID` | `server/.env.local` | Agora App ID |
| `AGORA_APP_CERTIFICATE` | `server/.env.local` | Agora App Certificate |
| `GOOGLE_API_KEY` | `server/.env.local` | Google API key for Gemini Live |
| `AGENT_BACKEND_URL` | `web/.env.local` | FastAPI URL that Next.js rewrites `/api/*` to. The dev scripts set it for you. |

Start both processes:

```bash
bun run dev            # FastAPI on :8000, Next.js on :3000 (or the next free port)
bun run dev:parallel   # FastAPI on :8110, use this if port 8000 is taken
```

Open the Local URL that Next.js prints, pick a target language, press Start Translating, and speak.

## How it works

- The browser calls `/api/*`, and Next.js rewrites those requests to FastAPI.
- FastAPI issues the RTC and RTM token and starts the agent with a `GeminiLive` provider.
- The agent listens to your audio and speaks the translation. It does not chat, and it stays silent until you speak.
- The web UI shows what you said and the translation as two transcripts over RTM.

## Request options

The web UI sends these to `POST /api/startAgent`. Defaults and the language allow-list live in `server/src/agent.py`.

| Option | Default | Description |
| --- | --- | --- |
| `translateTo` | `es` | Target language |
| `echoTargetLanguage` | `false` | Also speak input that is already in the target language |

Supported language codes: `es`, `fr`, `ja`, `pt`, `zh`, `ko`, `hi`, `ar`, `de`, `pt-BR`, `pt-PT`, `zh-CN`, `zh-Hans`, `cmn`.

## Verify

```bash
(cd server && venv/bin/python3 -m pip install -r requirements-dev.txt && venv/bin/python3 -m pytest tests)
bun run verify
bun run verify:local:fastapi
bun run verify:web:proxy
```

These run without cloud credentials. For a real session, start the app with valid credentials, confirm the agent reaches `RUNNING`, and check that the translation plays.

## Deploy

Deploy `web/` and `server/` separately. Set `AGENT_BACKEND_URL` in the Next.js deployment to the public FastAPI URL, and keep `AGORA_APP_CERTIFICATE` and `GOOGLE_API_KEY` on the server.

See [ARCHITECTURE.md](./ARCHITECTURE.md), [AGENTS.md](./AGENTS.md), and the [recipe contract](./docs/ai/RECIPE.md) for the request flow and extension points. Licensed under [MIT](./LICENSE).
