# Phase 2 progress log

Resume from this file if a session ends. Each group lists what is done, what is pending and the exact next step.

## Environment notes (this machine)

- Python 3.12 venv: `backend/.venv` (`py -3.12 -m venv .venv`, then `pip install -e ".[dev]"`).
- Docker Postgres (pgvector/pgvector:pg16) is published on **port 55432** because local PostgreSQL services already use 5432 and 5433. Local `.env` sets `POSTGRES_PORT=55432` and `DATABASE_URL=...@localhost:55432/lifeos`.
- Backend tests: `TEST_DATABASE_URL=postgresql+psycopg://lifeos:lifeos@localhost:55432/lifeos_test .venv/Scripts/python -m pytest -q`
- Phase 1 baseline before Phase 2: backend 18 passed, frontend 14 passed.

## Group 1 — Inspection (done)

Phase 1 provides: FastAPI + sync SQLAlchemy 2 + Alembic, owner-scoped `OwnedRepository`, Argon2 + rotating refresh tokens,
audit log, storage abstraction (local), AI provider abstraction (Gemini, optional), reminder scanner (asyncio loop),
keyword search, React 19 + Vite 8 + Tailwind 4 + TanStack Query + Radix UI, Quick Add, search palette, settings, JSON export.

Fixed during inspection: `pyproject.toml` had no package discovery config, so `pip install -e .` (used by `make setup` and CI) failed.

### Key Phase 2 decisions

| Topic | Decision |
| --- | --- |
| Recurrence | One `recurrence` JSON rule (`freq`, `interval`, `weekdays`, `until`, `anchor`) shared by tasks, events and automations. Next task instance is created on completion; a partial unique index on `(series_id, due_date)` + `ON CONFLICT DO NOTHING` makes it idempotent. |
| Notifications | Single `notify()` service. `(user_id, dedupe_key)` unique index makes every scheduled job idempotent. Email deliveries are queued rows sent by the scheduler (status + error kept). |
| Scheduler | Phase 1 asyncio loop generalised into a job runner guarded by a Postgres advisory lock (safe with several API workers). |
| Calendar | FullCalendar v6 (+ luxon3 plugin for named time zones). Timed events store UTC instants + IANA zone; recurrence expands in wall-clock time so DST is handled. All-day events store dates. |
| Finance | `expenses` table renamed to `transactions` with `kind` (expense/income). Phase 1 `/expenses` API kept as a thin compatibility layer. |
| Documents | Stored outside the web root under `users/{user_id}/documents/{uuid}`; validated by extension + magic bytes; streamed; downloaded only via authenticated endpoint (frontend fetches a blob). |
| RAG | `knowledge_chunks` table (notes + documents) with a generated `tsvector` (always) and a `vector(768)` embedding (only when AI is configured **and** the user enables "Use my data with AI"). |
| AI actions | Model proposes actions in a fenced JSON block; server validates against strict schemas, stores them as `proposed`; nothing runs until the user confirms through a separate endpoint. |
| Restore | Upload → validate → staged job → preview with conflicts → confirm → single transaction; existing rows are never updated (skip or import as copies). |

## Checklist

Status: ☐ pending · ◐ in progress · ☑ done (verified by tests)

Backend (all ☑ — 91 tests passing, ruff + mypy strict clean, migration 0002 verified up/down with data):
- Group 2: ☑ tasks v2 · ☑ projects · ☑ recurrence · ☑ task reminders/deadlines · ☑ calendar (DST) · ☑ focus
- Group 3: ☑ notes v2 · ☑ ideas (convert) · ☑ bookmarks · ☑ documents (validation, streaming, quota) · ☑ extraction/chunking
- Group 4: ☑ AI provider v2 (timeouts, retries, streaming, embeddings) · ☑ chat + history · ☑ RAG (FTS + pgvector) · ☑ document assist · ☑ confirmed actions · ☑ quick capture parse
- Group 5: ☑ learning (revisions) · ☑ career · ☑ finance v2 (budgets, subscriptions, reports)
- Group 6: ☑ server tools (PDF extract/merge/split, convert, OCR if available) · ☑ universal search · ☑ briefing · ☑ weekly review
- Group 7: ☑ notifications center + email queue · ☑ automations · ☑ export/backup/restore · ☑ account deletion
- Security: ☑ rate limits (auth, AI, uploads, tools) · ☑ ownership checks on every FK · ☑ CSV formula escaping

Frontend (☑ — 42 tests passing, tsc clean, oxlint 0 errors, production build OK):
- ☑ types/api/resource helpers · ☑ navigation + routes · ☑ tasks/projects/focus · ☑ calendar · ☑ assistant · ☑ vault
- ☑ learning/career · ☑ finance · ☑ tools · ☑ automations · ☑ notifications page · ☑ briefing · ☑ settings (notifications, privacy/AI, data)
- ☑ quick add v2 (smart capture) · ☑ search palette v2 · ☑ dashboard v2 · ☑ tests
- Note: after `npm install`, clear `node_modules/.vite` if Vitest reports "failed to find the current suite".

Group 8 (☑):
- ☑ browser E2E: 7 workflows + phone/tablet responsive checks (Playwright + Edge), passing against dev servers and the Docker prod stack
- ☑ Docker images build (backend includes Tesseract OCR), prod override, nginx CSP/security headers (fixed inheritance bug), CI with alembic check + E2E
- ☑ OCR verified in container · ☑ SMTP transport verified with a local server · ☑ pg_dump/pg_restore round trip verified
- ☑ docs: PRODUCT_REQUIREMENTS, SYSTEM_ARCHITECTURE, DATABASE_DESIGN, API_DOCUMENTATION (generated), AI_ARCHITECTURE,
  SECURITY_AND_PRIVACY, TESTING_REPORT, DEPLOYMENT_GUIDE, USER_GUIDE, FEATURE_MATRIX, README; old ARCHITECTURE/API_OVERVIEW merged and removed

## Status: Phase 2 complete

Open items (need external resources): live Gemini verification with a real key; email delivery to a real inbox;
Firefox/Safari and physical-device testing; load testing; screenshots for the README.

## Next step

Add a GEMINI_API_KEY and run the assistant manually (see AI_ARCHITECTURE.md); configure SMTP and send a test notification.
Note: on this machine run Python edit scripts with PYTHONUTF8=1 (system default encoding is cp1252).
