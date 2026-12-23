# System architecture

LifeOS is a single-tenant-per-user web application: one React single-page app, one FastAPI service, one
PostgreSQL database (with `pgvector`) and a local file store. There is deliberately no message broker or
separate worker service; background work runs in an in-process scheduler that is safe to run in several
API workers.

```mermaid
flowchart LR
  B[Browser<br/>React 19 SPA] -- HTTPS --> C[Caddy<br/>TLS, HSTS<br/>production only]
  C --> N[nginx<br/>static files + /api proxy]
  N --> A[FastAPI<br/>uvicorn workers]
  A --> P[(PostgreSQL 16<br/>+ pgvector)]
  A --> F[[File storage<br/>users/&lt;id&gt;/documents]]
  A -. optional .-> G[Groq API]
  A -. optional .-> S[SMTP server]
  A --- J{{In-process scheduler<br/>advisory-locked}}
  J --> P
```

## Backend (`backend/app`)

| Layer | Contents |
| --- | --- |
| `api/v1/endpoints` | One router per module (tasks, projects, focus, events, notes, bookmarks, documents, finance, learning, career, ai, briefing, automations, notifications, search, data, tools, users, auth, system). |
| `api/crud.py` | Factory for owner-scoped CRUD routers (list/search/filter/sort/get/create/update/delete) with foreign-key ownership checks. Used by bookmarks, learning, career and subscriptions. |
| `services` | Business rules: `task_service` (recurrence), `calendar_service` (DST-aware expansion), `documents_service` (validation, streaming, extraction), `knowledge_service` (chunks, FTS, embeddings, hybrid retrieval), `ai/assistant` (prompts, tool loop, proposed actions), `ai/tools` (read-only user-scoped lookups), `ai/provider` (selection) + `ai/groq` (default) / `ai/gemini` (optional) over `ai/base`, `finance_service`, `learning_service`, `briefing_service`, `automation_service`, `backup_service`, `notifications` (+ `email`), `scheduler`. |
| `models` | SQLAlchemy 2 models; every user-owned table has a non-null `user_id` FK with `ON DELETE CASCADE`. |
| `repositories/owned.py` | Generic repository whose every query filters by `user_id` (Phase 1, reused everywhere). |
| `core` | Settings, errors, logging (structlog), security (Argon2id, JWT), rate limiting, monitoring hook. |
| `migrations` | Alembic: `0001` (Phase 1) and `0002` (Phase 2; renames `expenses` → `transactions` without data loss). |

### Request flow

`RequestContextMiddleware` assigns a request id, adds security headers and logs one structured line per request.
`get_current_user` decodes the access token. Handlers use `OwnedRepository` or explicit `user_id` filters.
Errors are normalised by central exception handlers (including AI provider errors).

### Background scheduler (`services/scheduler.py`)

Every `REMINDER_SCAN_INTERVAL_SECONDS` one process (whoever obtains `pg_try_advisory_lock`) runs these jobs:

| Job | Idempotency mechanism |
| --- | --- |
| reminders, task reminders, study reminders | per-row `notified_at` marker + notification dedupe key |
| deadlines, event reminders, career, subscriptions, briefings | `UNIQUE (user_id, dedupe_key)` on notifications |
| recurring tasks catch-up | `UNIQUE (series_id, due_date)` partial index + `ON CONFLICT DO NOTHING` |
| automations | `UNIQUE (automation_id, run_key)`; the run row is inserted before the action executes |
| documents | status transitions `pending → processing → ready/failed`; stuck jobs retried after 10 min |
| embeddings | only rows with `embedding IS NULL` for consenting users |
| emails | `notification_deliveries.status` (`pending → sent/failed`, max 3 attempts) |

A crash mid-tick is safe: rerunning a job never duplicates a notification, task, revision, transaction or run.

### Time and recurrence

- "Today" and day boundaries are always computed in the user's IANA time zone (`utils/time.py`).
- `utils/recurrence.py` implements daily/weekly(weekdays)/monthly/yearly rules with intervals and an end date;
  monthly rules clamp to the end of shorter months.
- Timed events store UTC instants and the IANA zone they were created in; recurring occurrences are
  generated at the same wall-clock time in that zone (DST-correct). All-day events store dates.

## Frontend (`frontend/src`)

| Area | Notes |
| --- | --- |
| Routing | `routes.tsx`; every module page is lazily loaded. Focus mode is a full-screen route outside the shell. |
| Data | TanStack Query. `lib/resource.ts` creates list/create/update/delete hooks with consistent invalidation; `services/api.ts` handles tokens, refresh-on-401, multipart uploads, authenticated blob downloads and SSE streaming. |
| UI | Radix primitives + Tailwind 4 design tokens (see `DESIGN_SYSTEM.md`), FullCalendar v6 (+luxon3 for named time zones), Recharts (lazy), react-markdown (raw HTML disabled). |
| Layout | Desktop sidebar with grouped sections; tablet/mobile bottom bar (Home, My Day, Quick add, Calendar, More); keyboard shortcuts (`Ctrl/⌘K`, `/`, `Q`, `G` then a letter). |

## Deployment shape

`docker-compose.yml` runs `db` (pgvector/pgvector:pg16), `backend` (migrations then uvicorn) and `frontend`
(nginx serving the build and proxying `/api`). `docker-compose.prod.yml` removes public DB/API ports, enables JSON
logs, secure cookies and restart policies. See `DEPLOYMENT_GUIDE.md`.

## Deliberate non-goals

- No Celery/Redis: the advisory-locked scheduler covers personal-scale workloads with fewer moving parts.
- No server-side fetching of bookmarked URLs (avoids SSRF).
- No bank connections, no external job submission, no autonomous agents.

## AI and deployment additions (Groq round)

- **AI provider:** `GroqProvider` (OpenAI-compatible Chat Completions over httpx) is the default. Only the backend
  calls Groq. Chat and embeddings are selected separately, because Groq has no embeddings: semantic search is
  off unless `EMBEDDING_PROVIDER=gemini`. Keyword search (PostgreSQL FTS) always works. See GROQ_INTEGRATION.md.
- **Assistant tool loop:** in personal mode the model can call read-only lookups (tasks, calendar, Vault search,
  global search, finance, learning). Each runs in its own DB session, limited to the requesting user, for at most
  4 rounds, streaming text between rounds. Writes go only through user-confirmed proposed actions.
- **Production topology** (`docker-compose.prod.yml`): Caddy (ports 80/443, automatic certificates) → nginx
  frontend → backend → PostgreSQL. Only Caddy publishes ports. The Groq key is a Compose secret. Every service
  has a restart policy and log rotation. Volumes: `pgdata`, `storage`, `caddy_data`, `caddy_config`.
