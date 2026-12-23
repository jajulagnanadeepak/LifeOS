# AI architecture

AI is optional. Groq is the default provider (details: [GROQ_INTEGRATION.md](GROQ_INTEGRATION.md)). Without `GROQ_API_KEY` every AI endpoint returns `503 ai_not_configured` with a clear message,
the UI explains how to enable it, and every other feature keeps working. No response is ever simulated.

## Provider abstraction (`services/ai/`: `base.py`, `groq.py`, `gemini.py`, `provider.py`)

```text
AIProvider: is_configured() · generate(messages, system, json_schema?, tools?) · stream(..., tools?) · embed(texts, task)
           capabilities: supports_tools · supports_embeddings
├── GroqProvider    default. /chat/completions (+SSE), strict json_schema, function calling, /models. No embeddings.
├── GeminiProvider  optional. generateContent, streamGenerateContent?alt=sse, batchEmbedContents. No tools.
└── NullProvider    always raises AINotConfiguredError
get_ai_provider()        ← AI_PROVIDER (groq | gemini | none)
get_embedding_provider() ← EMBEDDING_PROVIDER (auto | gemini | none); auto = chat provider if it can embed
```

| Concern | Implementation |
| --- | --- |
| Models | `GROQ_MODEL` (default `openai/gpt-oss-120b`). Optional Gemini: `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL` (768-dim output, used for embeddings only when `EMBEDDING_PROVIDER` selects it). |
| Tools | Personal mode with a tool-capable provider: read-only, user-scoped lookups (`services/ai/tools.py`), at most 4 rounds per turn. Writes stay proposed actions. |
| Timeouts | `AI_TIMEOUT_SECONDS` (60) per request. |
| Retries | `AI_MAX_RETRIES` (2) with exponential backoff for 429/5xx/timeouts; long `Retry-After` is not waited on. |
| Errors | `AIRateLimitError` (429), `AITimeoutError` (504), `AIProviderError` (502, includes blocked/invalid key), mapped to JSON errors. |
| Usage | input/output token counts stored per assistant message; `GET /ai/usage` sums the current month. |
| Rate limit | `AI_REQUESTS_PER_MINUTE` per user (default 20). |
| Key safety | The key lives only in server env; it is never returned by any endpoint (tested) or sent to the browser. |

Adding another provider means implementing the four methods and two capability flags and selecting it in `get_ai_provider()`.

## Conversation modes and consent

| Mode | What is sent to the provider | Requires "Use my data with AI" |
| --- | --- | --- |
| General | Only the user's messages and conversation history | No |
| My data | Plus a snapshot of the next 7 days (open tasks, events, reminders) and up to 6 retrieved passages from notes/documents | Yes |
| Documents | Plus passages from the selected documents only (ownership verified) | Yes |
| Document assistant (summary, key points, action items, explain) | The document's extracted text (up to `AI_MAX_DOCUMENT_CHARS`) | Yes |
| Briefing summary, prioritisation | The user's briefing/review JSON or open task list | Yes |
| Quick capture, study-plan and automation drafts | Only the text the user typed | No |

Consent (`privacy_ai_use_personal_data`) is off by default. Turning it off deletes all embeddings for the user.

## RAG pipeline

1. **Extraction** (`documents_service.extract`): PDF (pypdf, per page, ≤1000 pages), DOCX (paragraphs + tables),
   XLSX (rows as CSV, ≤20k rows), TXT/MD/CSV, images via Tesseract OCR when available. Text capped at 2M chars.
2. **Chunking** (`utils/text.chunk_text`): ~1200-char chunks with 150-char overlap, preferring paragraph and
   sentence boundaries; PDF chunks keep their page number as `location`.
3. **Indexing**: chunks go to `knowledge_chunks` with a generated `tsvector` (always, local only).
4. **Embeddings**: a scheduler job embeds chunks with `embedding IS NULL` for consenting users
   (`RETRIEVAL_DOCUMENT`, 768 dims, batches of 64).
5. **Retrieval** (`knowledge_service.retrieve`): semantic search (pgvector cosine distance with a
   `RETRIEVAL_QUERY` embedding) and keyword search (`websearch_to_tsquery`, falling back to OR-prefix matching)
   are merged with reciprocal-rank fusion. Every query filters by `user_id` (and by document ids in Documents mode).
6. **Generation**: passages are numbered `[S1]…`, fenced inside `<data>` tags, and the model is told to cite them.
   The reply stores the cited sources with links back to the note or document.

## Untrusted content

- Retrieved text, task titles and document content are treated as data: the system prompt states that text inside
  `<data>` must never be followed as instructions.
- Before insertion, code fences, `</data>` and the actions marker are neutralised so stored content can't
  impersonate the prompt structure (tested with an injection payload inside a document).

## Actions with explicit confirmation

The model may append a fenced `lifeos-actions` JSON block. The server:

1. parses it and keeps only allowed types (`create_task`, `create_note`, `create_reminder`, `create_event`,
   `create_study_plan`), each validated by a strict Pydantic schema (invalid or unknown proposals are dropped);
2. strips the block from the visible answer and stores proposals with status `proposed`;
3. executes nothing until the user calls `POST /ai/messages/{id}/actions/{action_id}` with `confirm`
   (optionally with an edited payload, validated again) or `dismiss`. An action can run only once.

There is no code execution, no SQL generation and no unrestricted database access.

## Streaming

`stream: true` returns Server-Sent Events. nginx disables buffering for `/api/v1/ai/`. The reply is saved with a
fresh DB session when the stream finishes; on provider errors an `error` event is sent and nothing is stored as an answer.

## Testing without a key

Tests inject a deterministic fake provider (`tests/conftest.py::FakeAI`) through `set_ai_provider()`. It is never
used by the application itself. The real `GroqProvider` HTTP code is tested against a local fake Groq server
(`tests/test_groq_provider.py`). A live Groq call was **not** exercised in this environment (no key was provided).
Run `tests/test_groq_live.py` or `scripts/verify_groq.py` with a key; see `TESTING_REPORT.md`.
