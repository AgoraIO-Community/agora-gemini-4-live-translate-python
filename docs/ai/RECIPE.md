---
recipe_version: 0.1.0
recipe_slug: agora-gemini-4-live-translate-python
recipe_name: Gemini 4 Live Translate Speech Translation for Python
recipe_status: experimental
extension_points:
  - id: api.routes
    name: Browser-facing API routes
  - id: agent.managed-config
    name: Translation target language, echo toggle, and voice
  - id: web.conversation-ui
    name: Conversation UI panels and controls
  - id: verification.contracts
    name: Contract and local smoke verification
invariants:
  - id: api.rewrite-boundary
    summary: Browser calls stay on /api/* and Next rewrites to FastAPI.
  - id: secrets.server-only
    summary: Agora App Certificate and BYOK keys stay in the Python backend.
  - id: token.uid-concrete
    summary: Backend resolves missing, zero, or negative UIDs before issuing RTC+RTM tokens.
stable_contracts:
  - id: env.required
    summary: AGORA_APP_ID, AGORA_APP_CERTIFICATE, and GOOGLE_API_KEY are required by FastAPI (no new secrets for EAP); AGENT_BACKEND_URL is required by deployed web rewrites.
  - id: api.core-routes
    summary: GET /api/get_config, POST /api/startAgent, and POST /api/stopAgent remain the browser-facing contract.
  - id: response.envelope
    summary: Successful backend responses use { code, msg, data }.
---

# Recipe Contract

This recipe (`agora-gemini-4-live-translate-python`, carved out of the combined Gemini EAP recipe) defines the reusable surface for a Python-backed live speech translation quickstart with a Next.js web client. The conversational version (`gemini-4-live`) is `agora-gemini-4-live-python`.

## Recipe Role

- Role: `base` quickstart recipe.
- Target audience: developers bootstrapping a production-style Conversational AI app with a Python FastAPI backend and Next.js web client.
- Reuse model: install the unpublished preview SDK editable (temporary), configure three secrets, run, then customize the MLLM or UI.

## Recipe Scope

This base recipe provides a copyable split-process starter with:

- Python FastAPI token generation and managed agent lifecycle.
- Next.js browser UI with RTC audio, RTM events, transcript, metrics, and connection status.
- Rewrite-only `/api/*` browser facade that hides backend placement.
- One Gemini MLLM (`gemini-4-live-translate`, EAP) handles speech in and translated speech out end to end; there is no separate STT, LLM, or TTS stage.
- Contract and local smoke verification that do not require live Agora calls.

## Baseline Implementation Guidance

This Gemini demo is adapted from the Python-backed Agora quickstart. Use its source and progressive disclosure docs as the starting point for further customization.

Do not recreate Agora ConvoAI integration from memory. Provider schemas, SDK builder fields, token behavior, and RTM event details can drift. For a new baseline implementation, follow [L1/L2/from_scratch_bootstrap.md](L1/L2/from_scratch_bootstrap.md) while copying verified patterns from this repo.

## Extension Points

| ID | Surface | How to extend | Required follow-up |
| -- | ------- | ------------- | ------------------ |
| `api.routes` | `server/src/server.py`, `web/next.config.ts`, `web/src/services/api.ts` | Add FastAPI route, add rewrite, add browser fetch helper. | Extend `web/scripts/verify-api-contracts.ts`; add smoke coverage if the route belongs in local verification. |
| `agent.managed-config` | `server/src/agent.py` | Change the translation wiring. The `/join` body is intentionally minimal (the SDK's GA Gemini Live body plus RTM, `translate_to`, `echo_target_language`, and the transcribe and metrics flags); do not add other optional keys without updating the key-set test. Never send a prompt, greeting, or tools to the translate model. |
| `web.conversation-ui` | `web/src/components/*`, `web/src/lib/conversation.ts` | Customize pre-call, transcript, metrics, connection status, microphone, or visualizer UI. | Preserve RTC/RTM lifecycle ownership and transcript UID normalization. |
| `verification.contracts` | `web/scripts/*.ts`, root `package.json` | Add contract checks for new browser/backend boundaries. | Keep checks runnable without live Agora credentials where possible. |

## Invariants

- Browser code calls only `/api/get_config`, `/api/startAgent`, and `/api/stopAgent` for the default recipe flow.
- Next.js owns the browser-facing `/api/*` paths only through rewrites; do not add `web/app/api/**/route.ts` for agent or token logic.
- FastAPI owns token generation, `AGORA_APP_CERTIFICATE`, BYOK provider keys, and agent lifecycle.
- The backend returns one RTC+RTM-capable token from `get_config`; it must be issued for a concrete non-zero UID.
- `LandingPage.tsx` coordinates config fetch, agent start, RTM login, token renewal, and call teardown.
- `ConversationComponent.tsx` owns RTC join, microphone publish, `AgoraVoiceAI` initialization, transcript/state/metrics listeners, and explicit end-call media release.
- The Google API key stays server-side; the Gemini MLLM configuration stays in the FastAPI agent.

## Stable Contracts

| Contract | Stable shape |
| -------- | ------------ |
| Required backend env | `AGORA_APP_ID`, `AGORA_APP_CERTIFICATE`, `GOOGLE_API_KEY` |
| Backend port | Pass `PORT` only at launch; the default is `8000`. |
| Required web deploy env | `AGENT_BACKEND_URL` |
| `GET /api/get_config` | Query `channel?`, `uid?`; returns `data.app_id`, `data.token`, `data.uid`, `data.channel_name`, `data.agent_uid`. |
| `POST /api/startAgent` | Body `{ channelName, rtcUid, userUid, model?, translateTo?, echoTargetLanguage?, parameters? }`; the model is fixed to `gemini-4-live-translate`; an optional `model` must equal it (else 400 `Invalid model`); `translateTo` defaults to `es` and must be on the vendor allow-list (else 400); `echoTargetLanguage` defaults to false; any `thinkingLevel` gets a 400 (`thinking_level is not supported by gemini-4-live-translate`). |
| `POST /api/stopAgent` | Body `{ agentId }`; returns `{ code: 0, msg: "success" }`. |
| Success envelope | `{ "code": 0, "msg": "success", "data": ... }` where route has data. |
| Verification entry points | `bun run verify:web`, `bun run verify:backend`, `bun run verify:web:proxy`, `bun run verify:local:fastapi`, `bun run verify:local`. |

## Internal / Subject to Change

- Exact visual layout, component composition, Tailwind classes, and asset choices under `web/src/components/`.
- The EAP model ID (it may change when the EAP ends), VAD timing, and voice IDs; update docs and tests when changing them.
- In-memory `Agent._sessions` implementation details; the stable behavior is start by channel/user and stop by returned `agent_id`.
- Verification implementation internals under `web/scripts/`; the stable surface is the root script names and what they assert.
- `agora-agents` SDK minor-version behavior; this recipe currently requires the unpublished `preview-gemini-eap` build and will pin a release once published.

## EAP and preview caveats

- This recipe targets the early-access (EAP) model `gemini-4-live-translate`. It runs only on the Agora EAP host behind the `agora-feature: gemini` header (the SDK adds both); access depends on your Agora and Google accounts being enabled for the EAP.
- **Temporary SDK install.** EAP support lives in the unpublished `preview-gemini-eap` branch of `agora-agents-python`. Until it is published, install it editable into `server/venv`: `AGORA_AGENTS_SDK_PATH=/path/to/agora-agents-python bash server/scripts/setup_venv.sh`, or `server/venv/bin/python3 -m pip install -e /path/to/agora-agents-python`. When the SDK ships, replace this with a pinned `agora-agents` release in `server/requirements.txt` and `pyproject.toml`.
- Do not hand-roll the URL, voice, or headers. The EAP models follow the GA Gemini Live path: the SDK sends the same body as `models/gemini-3.8-live` (`advanced_features.enable_mllm: true` with no `mllm.enable`, url `https://generativelanguage.googleapis.com`, voice `Puck`, `parameters.audio_scenario: "default"`) and picks the preview host and `agora-feature: gemini` header from the model name alone.
- `gemini-4-live-translate` (Live Translate) is speech in, translated speech out. `translateTo` must be on the vendor allow-list: `es fr ja pt zh ko hi ar de pt-BR pt-PT zh-CN zh-Hans cmn`. Codes such as `es-ES`, `en-US`, `ja-JP`, `de-DE`, `ko-KR`, `es-MX`, and `spa` fail mid-stream with an opaque `1007` close, so the backend returns 400 for them. `echoTargetLanguage` defaults to false.
- While translating, the Agora extension drops instructions, tools, and `media_resolution`, so the backend sends no prompt, greeting, or tools: live-tested, the translate model never spoke a greeting and translated the question instead of following a prompt.
- The translate model has no thinking level; the backend rejects `thinkingLevel` with a 400.

## Related Progressive Disclosure Docs

- `L1/01_setup.md` — setup, env, and command reference.
- `L1/02_architecture.md` — request flow and component topology.
- `L1/05_workflows.md` — common modification workflows.
- `L1/06_interfaces.md` — route, rewrite, env, and event contracts.
- `L1/L2/from_scratch_bootstrap.md` — implementation map for recreating the Python-backed quickstart recipe.
- `L1/L2/managed_agent_config.md` — full agent config detail.
- `L1/L2/session_lifecycle.md` — RTC/RTM/session orchestration.
