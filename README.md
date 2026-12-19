# LifeOS

**Everything you need. One simple workspace.**

LifeOS is a private, self-hosted personal workspace that brings your day, your knowledge, your learning and
your money together: tasks and projects, a calendar, notes, ideas, bookmarks and documents, an optional AI
assistant that can answer from your own data, learning and career tracking, personal finance, everyday tools,
notifications, automations and full data portability. It works on desktop, tablet and phone.

## Features

| Area | Highlights |
| --- | --- |
| **Home & Briefing** | Greeting, today's progress, priorities, upcoming events, recent notes and documents, learning and spending at a glance; daily briefing and weekly review built only from your records |
| **My Day** | Tasks with status, priority, due date/time, project, category, tags, reminders and repeat rules (no duplicate instances); My Day, Upcoming, filters, projects with progress; Pomodoro focus mode |
| **Calendar** | Day/week/month/agenda, repeating events that stay correct across daylight-saving changes, reminders, task links |
| **My Vault** | Markdown notes with autosave, folders and tags; ideas you can turn into tasks/projects; bookmarks; secure documents (PDF, Word, Excel, text, CSV, images) with text extraction, preview and full-text search |
| **Assistant** (optional) | Gemini through a provider abstraction; general, "my data" and document modes; retrieval over your notes and documents with citations; proposes tasks/notes/reminders/events/study plans that run only after you confirm; streaming; history |
| **Learning & Career** | Skills, goals, study plans (AI drafts optional), sessions with spaced revisions, practice tracker, job applications, interviews, follow-ups, resume versions, interview question bank |
| **Finance** | Income and expenses, custom categories, budgets with 80%/100% alerts, subscriptions with renewal reminders, monthly and category reports, per-user currency |
| **Tools** | PDF extract/merge/split, OCR, file conversion, text/JSON/SQL/regex/Base64/URL/UUID/hash utilities, calculator, date difference, countdown, unit converter, checklist |
| **Everywhere** | Quick Add with natural-language capture (`Q`), universal search (`Ctrl/⌘ K`), notifications (in-app, email, browser), automations, CSV/JSON/ZIP export, validated restore, dark and light themes |

## Screenshots

_Add screenshots here after your first run_ (Home, My Day, Calendar, Vault, Assistant, Finance on desktop and phone).
Suggested location: `docs/screenshots/`.

## Architecture

```
Browser (React 19 SPA) ──HTTPS──> nginx (static + /api proxy, CSP) ──> FastAPI (uvicorn)
                                                                     ├── PostgreSQL 16 + pgvector
                                                                     ├── File storage (outside web root)
                                                                     ├── In-process scheduler (advisory lock)
                                                                     └── optional: Gemini API, SMTP
```

Details: [System architecture](docs/SYSTEM_ARCHITECTURE.md) · [Database design](docs/DATABASE_DESIGN.md) ·
[AI architecture](docs/AI_ARCHITECTURE.md) · [Security & privacy](docs/SECURITY_AND_PRIVACY.md).

## Technology stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 + pgvector, Pydantic 2, Argon2, PyJWT,
  structlog, httpx, pypdf, python-docx, openpyxl, Pillow, Tesseract (optional)
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI, TanStack Query, React Router, React Hook Form + Zod,
  FullCalendar, Recharts, react-markdown
- **Testing:** pytest (real PostgreSQL), Vitest + Testing Library, Playwright
- **Ops:** Docker Compose, nginx, GitHub Actions

## Installation

### Docker (recommended)

```bash
cp .env.example .env        # set SECRET_KEY; optionally GEMINI_API_KEY and SMTP_*
docker compose up --build -d
```

Open http://localhost:8080 (API docs at http://localhost:8000/api/docs). Migrations run automatically.
If those ports are taken, set `WEB_PORT`, `API_PORT` or `POSTGRES_PORT` in `.env`.

### Local development

Requirements: Python 3.12+, Node 22+, PostgreSQL 16 with pgvector (or `make db` for Docker).

```bash
make setup     # venv + pip install -e ".[dev]" + npm ci + .env
make db        # PostgreSQL (pgvector) in Docker
make migrate   # alembic upgrade head
make api       # http://localhost:8000 (reload)
make web       # http://localhost:5173 (proxies /api)
```

## Environment configuration

All settings come from environment variables; see [.env.example](.env.example) for the full list. The important ones:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | JWT signing key (required in production) |
| `DATABASE_URL` / `POSTGRES_*` | Database connection |
| `APP_BASE_URL`, `CORS_ORIGINS`, `COOKIE_SECURE` | Public URL, allowed origins, secure cookies behind HTTPS |
| `GEMINI_API_KEY` (+ `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`) | Optional AI |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | Optional email |
| `MAX_UPLOAD_MB`, `USER_STORAGE_QUOTA_MB`, `LOCAL_STORAGE_PATH` | Documents |
| `SENTRY_DSN` | Optional error monitoring |

## Running and keyboard shortcuts

| Keys | Action |
| --- | --- |
| `Ctrl/⌘ K` or `/` | Search everything |
| `Q` | Quick add |
| `G` then `H D C A V L F T` | Go to Home, My Day, Calendar, Assistant, Vault, Learning, Finance, Tools |
| `Space` (Focus mode) | Start/pause the timer |

See the [User guide](docs/USER_GUIDE.md).

## Testing

```bash
make test      # backend pytest (needs a lifeos_test database or TEST_DATABASE_URL) + frontend vitest
make lint      # ruff, mypy --strict, oxlint, tsc
make e2e       # Playwright browser workflows (with `make api` and `make web` running)
```

Latest results: backend 91 passed, frontend 42 passed, browser E2E 9 passed (against both dev servers and the
Docker production stack). See the [Testing report](docs/TESTING_REPORT.md), including what is not yet verified
(live Gemini calls, delivery to a real inbox).

## Deployment

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```

Put HTTPS in front, set production secrets, and schedule backups. Full instructions, backup/restore commands and
optional cloud notes: [Deployment guide](docs/DEPLOYMENT_GUIDE.md).

## Documentation

[Product requirements](docs/PRODUCT_REQUIREMENTS.md) · [Feature matrix](docs/FEATURE_MATRIX.md) ·
[API documentation](docs/API_DOCUMENTATION.md) · [Design system](docs/DESIGN_SYSTEM.md) ·
[Development guide](docs/DEVELOPMENT_GUIDE.md) · [Phase 2 progress log](docs/PHASE2_PROGRESS.md)
