# Groq integration

LifeOS uses [Groq](https://console.groq.com/docs/quickstart) as its default AI provider. AI is optional:
without a key, every AI endpoint returns `503 ai_not_configured` with a clear message, and every other
module keeps working. Gemini code is still there as an optional provider. Normal operation doesn't need it.

## Configuration

Set these in `.env` (development) or as a Docker secret (production):

```env
AI_PROVIDER=groq
GROQ_API_KEY=            # from https://console.groq.com/keys; or the file secrets/groq_api_key in production
GROQ_MODEL=openai/gpt-oss-120b
GROQ_REASONING_EFFORT=low   # low | medium | high
AI_TIMEOUT_SECONDS=60
AI_MAX_RETRIES=2
AI_REQUESTS_PER_MINUTE=20   # per user
EMBEDDING_PROVIDER=auto     # auto | gemini | none (see "Embeddings")
```

| Variable | Default | Notes |
| --- | --- | --- |
| `AI_PROVIDER` | `groq` | `groq`, `gemini` or `none` |
| `GROQ_API_KEY` | empty | Read only by the backend. If it's blank, the backend reads `/run/secrets/groq_api_key` instead. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Any Groq chat model ID. Strict JSON is used only for the gpt-oss models. |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Change only for a proxy or for tests |
| `GROQ_REASONING_EFFORT` | `low` | Sent only to reasoning models (gpt-oss) |

The key is never sent to the browser. The web app only calls the LifeOS API (CSP `connect-src 'self'`), and the
backend is the only component that talks to Groq. The key never appears in logs, API responses or the frontend
bundle. Tests check this for `/ai/status`, `/system/ai-status` and `/system/capabilities`.

## Model choice: `openai/gpt-oss-120b`

Checked against Groq's documentation on 2026-12-22 (console.groq.com/docs/models and the model page):

| Property | Value |
| --- | --- |
| Status | **Production** model (not preview, not deprecated) |
| Context window / max completion | 131,072 / 65,536 tokens |
| Tool use (function calling) | Yes. Parallel tool calls: no. LifeOS sends `parallel_tool_calls: false`. |
| Structured outputs | JSON Schema with `strict: true` (constrained decoding), and JSON Object Mode |
| Reasoning | Yes: `reasoning_effort` low/medium/high and `include_reasoning` |
| Embeddings | Groq has **no embeddings API** |

Other production chat models are `openai/gpt-oss-20b`, `llama-3.3-70b-versatile` and `llama-3.1-8b-instant`. For a
non-gpt-oss model, LifeOS switches structured output to JSON Object Mode and puts the schema in the prompt.

Availability depends on the account, so `scripts/verify_groq.py --direct` checks it with `GET /models`. Run it
whenever you change `GROQ_MODEL`.

## Implementation

The code is in `backend/app/services/ai/`:

```
base.py      provider-neutral types: ChatMessage, ToolCall, ToolSpec, AIResult, errors, AIProvider protocol
groq.py      GroqProvider: OpenAI-compatible Chat Completions over httpx (no SDK dependency)
gemini.py    GeminiProvider (optional)
provider.py  get_ai_provider() / get_embedding_provider() select providers from settings
tools.py     read-only LifeOS lookup tools for the assistant
assistant.py prompts, retrieval, the tool loop, proposed actions
```

| Capability | How it works |
| --- | --- |
| Chat completion | `POST /chat/completions` with the system prompt as the first message, then the history |
| Streaming | `stream: true` with `stream_options.include_usage`. Parses SSE `data:` lines up to `[DONE]`. Text deltas are yielded as they arrive, followed by one final result. |
| Conversation history | The last 20 messages, up to 16,000 characters, loaded from the database for each turn (`assistant.history`) |
| System prompts and context | The system prompt carries date, time zone, rules and the action format. Personal data goes in a fenced `<data>` block. |
| Structured JSON | gpt-oss models get `response_format: {type: json_schema, json_schema: {strict: true}}`. The schema is converted for strict mode (every property required, `additionalProperties: false`, optional fields made nullable), and those nulls are removed from the reply. If Groq rejects a schema, the request is retried once in JSON Object Mode. Used by quick capture, prioritize, study plan and automation drafts. |
| Tool calling | `tools`, `tool_choice` and `parallel_tool_calls: false`. Streamed tool-call fragments are assembled by index. Tool results go back as `role: "tool"` messages. |
| Timeouts | `AI_TIMEOUT_SECONDS` for every request. A timeout becomes `504 ai_timeout`. |
| Retries | Up to `AI_MAX_RETRIES` on 429, 498, 500, 502, 503 and 504, and on network errors, with exponential backoff. A `Retry-After` of 5 s or less is waited out; a longer one fails at once with the wait time in the message. Streams are retried only before any text has been sent. |
| Rate limits | Groq's 429 and 498 become `429 ai_rate_limited`. LifeOS also limits each user to `AI_REQUESTS_PER_MINUTE` requests, so one user can't use up the Groq quota. |
| Errors | 401/403 means the key was rejected ("check GROQ_API_KEY"). 404 means the model isn't available. 413 means the request was too large. 400/422 means the request was rejected, with Groq's message. An empty answer, or one cut off by `length`, is treated as an error, never stored as a reply. A mid-stream `error` event is passed to the user. |
| Token usage | `prompt_tokens` and `completion_tokens` come from `usage` or `x_groq.usage`. Tool rounds are added together. Usage is stored per assistant message (`GET /ai/usage` gives monthly totals) and logged as an `ai_usage` event (counts only, never content). |
| Avoiding unnecessary calls | No model check per request. At most 4 tool rounds per turn. A per-user rate limit. Reasoning tokens get headroom (`max_completion_tokens` = requested + 1024/3072/8192) so answers aren't cut off and retried. `include_reasoning: false` keeps reasoning text out of responses. |

### Assistant tools (function calling)

Tools are offered only in **personal** mode. That mode already requires the user's consent ("Use my data with
AI"), and the provider must support tools. General mode never gets them. Every tool is **read-only** and limited
to the requesting user's ID, and the model can't pick a user.

| Tool | Returns |
| --- | --- |
| `list_tasks(status, due_from, due_to, text)` | up to 30 tasks |
| `list_calendar_events(start_date, end_date)` | events, recurring ones expanded, for at most 62 days |
| `search_notes_and_documents(query)` | Vault passages, added to the reply's citations as `[S#]` |
| `search_lifeos(query)` | global keyword search over all record types |
| `finance_summary(month)` | income, expenses, categories, budgets, subscriptions |
| `learning_overview()` | skills, goals, weekly stats, upcoming sessions, revisions due |

Tool results are wrapped in `<data>` and cleaned, so record text can't pose as instructions. Invalid arguments and
unknown tool names come back to the model as an error message. If the user withdraws consent, tools refuse.
Nothing can be created through a tool. Creating things still goes through **proposed actions**: the model proposes
a task, note, reminder, event or study plan, and nothing is created until the user confirms it with a separate
request.

### Embeddings

Groq doesn't offer embeddings. With `EMBEDDING_PROVIDER=auto` and Groq for chat, semantic search is off.
Search, RAG and the tools use PostgreSQL full-text (keyword) search, which works for everyone. `/ai/status`
reports this as `semantic_search: false`. To add semantic search, set `EMBEDDING_PROVIDER=gemini` and
`GEMINI_API_KEY`. pgvector stays configured either way.

## Verification

| Kind | Where | What it proves |
| --- | --- | --- |
| **Mocked** (default suite) | `backend/tests/test_groq_provider.py` | The real `GroqProvider` code against a local HTTP server that speaks Groq's request and response formats: request building, history, reasoning parameters, strict and object JSON modes with fallback, tool calls (request, response, tool-result round trip), SSE streaming with both usage formats, streamed tool-call assembly, mid-stream errors, retries, Retry-After, 401/403/404/413/400/498/timeout mapping, `/models`, secret-file loading, the assistant tool loop through the API (streaming and not), user isolation of tool data, the round cap, no tools in general mode, and no secrets in status endpoints. No network, no key. |
| **Live** (opt-in) | `backend/tests/test_groq_live.py` | Real calls to `api.groq.com`: the model is listed, chat with history, streaming, strict JSON, a tool-calling round trip, an invalid key is rejected. Skipped unless `GROQ_API_KEY` is set. |
| **Live** (manual) | `scripts/verify_groq.py --direct` / `--base URL` | The same checks directly, or end to end through a running LifeOS API, including document RAG, confirmed actions and personal-mode tool lookups. Prints real model output. |

```bash
cd backend
GROQ_API_KEY=gsk_... .venv/Scripts/python -m pytest tests/test_groq_live.py -v
GROQ_API_KEY=gsk_... .venv/Scripts/python ../scripts/verify_groq.py --direct
```

**Status:** live Groq verification was **not run**. No Groq API key was available on this machine. All
Groq behaviour above was verified against the mocked server only. See TESTING_REPORT.md.
