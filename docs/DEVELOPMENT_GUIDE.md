# Development guide

## Prerequisites
Python 3.12+, Node 22+, PostgreSQL 16 (local or `make db`), Docker for the full stack.

## First run
```bash
cp .env.example .env
make setup && make db && make migrate
make api    # terminal 1
make web    # terminal 2 → http://localhost:5173
```

## Environment variables
See `.env.example`. Important ones:
| Variable | Default | Notes |
| --- | --- | --- |
| `SECRET_KEY` | dev placeholder | **Required** in production (startup fails if left as the placeholder) |
| `DATABASE_URL` | `postgresql+psycopg://lifeos:lifeos@localhost:5432/lifeos` | |
| `ACCESS_TOKEN_EXPIRE_MINUTES` / `REFRESH_TOKEN_EXPIRE_DAYS` | 15 / 14 | |
| `COOKIE_SECURE` | false | Set true behind HTTPS |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated; only needed for cross-origin clients |
| `GROQ_API_KEY` | empty | Optional; with `AI_PROVIDER=groq` (default) enables the assistant, quick capture and AI helpers. See ENVIRONMENT_SETUP.md. |
| `SMTP_HOST` … `SMTP_FROM` | empty | Optional email notifications and reset emails |
| `MAX_UPLOAD_MB` / `USER_STORAGE_QUOTA_MB` | 25 / 2048 | Document limits |
| `REMINDER_SCANNER_ENABLED` | true | In-process scheduler; safe with several workers (advisory lock) |
| `RATE_LIMIT_ENABLED` | true | Turn off for local load/E2E testing |
| `TEST_DATABASE_URL` | `…/lifeos_test` | Backend tests |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Dev proxy target |

## Quality checks
```bash
make lint   # ruff, ruff format --check, mypy --strict, oxlint, tsc
make test   # pytest (real Postgres) + vitest
make build  # production frontend
make e2e    # Playwright browser tests (needs `make api` + `make web`; uses installed Edge by default)
```
CI (`.github/workflows/ci.yml`) runs lint, types, tests, `alembic check`, the build and the browser E2E suite.
On Windows without `make`, run the commands from the Makefile directly (venv binaries are in `.venv/Scripts`).
If Vitest reports "failed to find the current suite": delete `frontend/node_modules/.vite`; on Windows also run it
from a shell whose working directory uses an upper-case drive letter (`C:\...`, e.g. PowerShell). A lower-case
`c:\` working directory (as some editor terminals use) makes Vite load two copies of Vitest.

Cross-browser E2E: `npx playwright install firefox webkit` once, then `npx playwright test` runs desktop Chromium
(Edge), Firefox, WebKit, Android (Pixel 7) and iPad projects. Performance tooling lives in `scripts/perf/`
(seed an isolated `*_perf` database, profile endpoints, load test); live AI checks in `scripts/verify_groq.py` (Groq) and `scripts/verify_gemini.py` (optional Gemini).

## Adding a new personal-data module (pattern)
1. Model in `app/models/` with `user_id` FK (`ondelete=CASCADE`), timestamps, `(user_id, …)` index. Export it from `app/models/__init__.py`.
2. `make migration m="add <thing>"`, review, `make migrate`.
3. Schemas in `app/schemas/`.
4. Endpoints: for plain CRUD use `build_crud_router(CrudSpec(...))` from `app/api/crud.py` (search, filters, sort and foreign-key ownership checks included); otherwise use `OwnedRepository(db, Model, user.id)`. Register the router in `api/v1/router.py`.
5. Add the type to `frontend/src/types/api.ts`, a resource in `features/resources.ts` (`makeResource`), a page and a lazy route in `routes.tsx`. `components/common/RecordDialog` builds simple forms from a field list.
6. Optionally add a search source in `services/search_service.py` and a Quick Add form.
7. Add an isolation test.

## Password reset in development
With SMTP configured, a reset email is sent. Without it, `POST /auth/password-reset/request` logs the token (`password_reset_token_dev_only`) in non-production environments; open `/reset-password?token=<token>`.

## Scheduler jobs
`app/services/scheduler.py` lists every background job. Run one tick manually in a shell:
`python -c "from app.db.session import SessionLocal; from app.services.scheduler import run_tick; print(run_tick(SessionLocal()))"`.

## Docker
`docker compose up --build -d` starts `db` (pgvector/pg16), `backend` (migrates then serves on :8000) and `frontend` (nginx on :8080, proxies `/api`). Data persists in the `pgdata` and `storage` volumes. Production: see `DEPLOYMENT_GUIDE.md`.
