# Testing report

## Production preparation (2026-12-23)

| Check | Result | Status |
| --- | --- | --- |
| `lifeos-local` stopped gracefully (`stop`, not `down`); all volumes kept | db "shut down" logged; backend "Application shutdown complete" for both workers (the uvicorn parent still reports exit 137 after a clean shutdown) | PASS |
| Backup of the original `lifeos_pgdata` and `lifeos_storage` (temporary read-only server, no ports) | `backups/lifeos-original-db-20261223-011832.dump` (110,575 B) and `...-storage-...tar.gz` (352 B, 1 file), plus a `.sha256` file | PASS |
| Backup verification | `pg_restore --exit-on-error` into a scratch DB: no errors. Row counts identical across 39 tables. The document's SHA-256 matches the DB. The checksum file verifies. | PASS |
| Restore rehearsal (stand-in for the final environment): new volumes; DB initialised from `secrets/postgres_password`; backend in `ENVIRONMENT=production` with `/run/secrets` | 39/39 tables identical. 12/12 users authenticate with the production `SECRET_KEY`. Through the API: tasks 6, notes 1, documents 1, transactions 3, all matching. Document SHA-256 matches; another user gets 404; `/api/docs` gives 404. | PASS |
| Restore into the production server | no server yet | BLOCKED (approval) |
| Prod compose `config` (placeholder domain) | valid. Published ports only on proxy 80/443 tcp and 443 udp. Restart, log rotation and health checks on all 4 services. No secret value in the rendered config. | PASS |
| `caddy validate` (Caddy v2.11.9) | "Valid configuration", fmt clean | PASS |
| Secret files exist (`scripts/init-secrets.sh`, idempotent) | postgres_password (40 chars), secret_key (64 chars), groq_api_key (empty), smtp_password (empty) | PASS |
| Groq model availability / real request | `secrets/groq_api_key` is empty | BLOCKED |
| Backend tests (throwaway pgvector container) | 149 passed, 6 skipped (live Groq) | PASS |

## Local Docker validation (`lifeos-local`, 2026-12-23)

Compose project `-p lifeos-local` (base compose; its own volumes `lifeos-local_pgdata` and `lifeos-local_storage`;
the original `lifeos_*` volumes are untouched). No Groq key was configured, so the real Groq request is **BLOCKED**.

| Check | Result | Status |
| --- | --- | --- |
| `docker compose config --quiet` (base, and as `lifeos-local`) | valid | PASS |
| Prod overlay `config` (placeholder `LIFEOS_DOMAIN`, not started) | valid. Only Caddy publishes 80/443, all services restart, logs rotate, Groq key as a secret, a missing domain is refused. `config` doesn't check that `secrets/groq_api_key` exists. | PASS |
| Services healthy: db, backend, frontend | healthy | PASS |
| Migrations | `0002 (head)`. `alembic check`: no drift. Nothing re-runs on restart. | PASS |
| Backend tests | 147 passed, 6 skipped (live Groq). The new `.env`-location regression test passed in `test_security.py` (9/9). | PASS |
| Frontend unit tests / lint / typecheck | 42/42 (2 runs) / clean / clean | PASS |
| Browser E2E (Edge + Android emulation, isolated API :8001 + Vite :5174) | 14/14 | PASS |
| Module checks through nginx: auth, tasks, calendar, Vault, search, learning, finance, automations, notifications, dashboard, AI degradation, isolation | 41/41, after fixing 3 payload mistakes in the check script | PASS |
| Persistence after `docker compose -p lifeos-local restart` (DB row, uploaded file, note, transaction) | all present | PASS |
| Real Groq request | no `GROQ_API_KEY` | BLOCKED |

Defects found and fixed:

| Defect | Fix |
| --- | --- |
| A backend started from `backend/` (e.g. `make api`) read no `.env` and fell back to `localhost:5432`, the Windows PostgreSQL 17 service, which gave "password authentication failed" | `.env` is now loaded from fixed paths (repo root, then `backend/`), whatever the working directory. Regression test in `test_security.py`. |
| Backend container ignored SIGTERM (`sh -c` was PID 1), so `docker stop` killed it with exit 137 and no graceful shutdown | `exec uvicorn` in `backend/Dockerfile`. Verified "Shutting down → Finished server process". |
| Dev PostgreSQL published on `0.0.0.0` with the default password | Bound to `127.0.0.1` in `docker-compose.yml` |
| `/api` responses had duplicated `X-Content-Type-Options`, `X-Frame-Options` and `Referrer-Policy` (backend + nginx) | `proxy_hide_header` for the upstream copies in `frontend/nginx.conf`. Verified one of each. |

## Current results: Groq integration (2026-12-22/23)

Run on the Windows 11 dev machine: Python 3.12, Node 26, PostgreSQL 16 + pgvector in Docker (the `lifeos` Compose
project, isolated `lifeos_test` / `lifeos_e2e` databases), Microsoft Edge for browser tests. Every result below
came from actually running the suites. **Mocked** means a local fake Groq server; no test called the real
Groq API.

| Suite | Result | Status |
| --- | --- | --- |
| Baseline before changes (backend) | 111 passed | PASS |
| Backend unit + integration (real PostgreSQL, Alembic-migrated) | **147 passed, 6 skipped** | PASS |
| of which: Groq provider + assistant tool loop (mocked) | 36 passed | PASS |
| of which: live Groq tests (`test_groq_live.py`) | 6 skipped (no `GROQ_API_KEY`) | NOT TESTED / BLOCKED |
| Backend static checks: ruff check, ruff format, mypy | clean | PASS |
| Frontend unit + component (Vitest) | **42 passed** (4 of 4 runs with the Docker stack stopped). Under heavy load (DataPulse plus the LifeOS stack running) two lazy-route tests sometimes miss the 5 s `findBy` timeout (1 of 3 runs). | PASS (load-sensitive) |
| Frontend static checks: `tsc -b`, oxlint | clean | PASS |
| Browser E2E (Playwright, Edge desktop + Android emulation) | **14 passed** | PASS |
| Browser E2E Firefox / WebKit / iPad projects | not run in this session | NOT TESTED |
| API surface (OpenAPI) | 123 paths, 191 operations | PASS |
| Docker images build + base stack healthy (db, backend, frontend) | healthy | PASS |
| Local staging smoke test through nginx (`AI_PROVIDER=groq` without a key) | 16/16 checks | PASS |
| Data persists across `docker compose restart db backend` | task and note still there | PASS |
| Secrets in the built frontend bundle | none (only the `GROQ_API_KEY=…` instruction label) | PASS |
| `npm audit` | 0 vulnerabilities | PASS |
| `pip-audit -r requirements.txt` | 1 known: Pillow 13.0.0 CVE-2026-137940 (ImageMath only, no fix released) | PASS with accepted risk |
| Prod overlay (`docker-compose.prod.yml`) config/up | not run: needs your approval and production values | BLOCKED |
| Live Groq: models, chat, streaming, JSON, tools (`scripts/verify_groq.py --direct`) | 2026-12-23, real key, `openai/gpt-oss-120b`: 7/7 passed (model listed, chat, history, streaming, strict JSON, tool-call round trip, invalid key mapped to a clear error). End-to-end `--base` against a deployed API: not run yet. | PASS (direct) |

### Defects found and fixed in this round

| Defect | Fix | Regression test |
| --- | --- | --- |
| Gemini was the default and the only real provider. The UI and the 503 message asked for `GEMINI_API_KEY`. | `GroqProvider` added. `AI_PROVIDER=groq` is the default. The messages and UI name Groq. | `test_groq_is_the_default_provider_and_needs_no_gemini_key`, `modules.test.tsx` (Assistant) |
| Embeddings went through the chat provider. With Groq, which has no embeddings API, every search and scheduler tick would have made a failing embed call. | A separate `get_embedding_provider()` with `EMBEDDING_PROVIDER=auto`. With Groq it's keyword search. | `test_groq_is_the_default_provider_and_needs_no_gemini_key`, `test_embed_is_unsupported` |
| The assistant could only use the snapshot and passages chosen up front, so it couldn't look up other data before answering. | Read-only, user-scoped function-calling tools in personal mode | `test_assistant_streams_with_read_only_tools_scoped_to_the_user` and 4 more |
| A blank `GROQ_API_KEY=` / `GEMINI_API_KEY=` in `.env` counted as "configured" when it contained whitespace | Blank keys are normalised to "not set" | `test_blank_api_keys_count_as_not_configured` |
| The frontend tests `navigates between sections` and `opens the full editor` hit the 5 s Vitest timeout on a loaded machine (flaky in 3 of 4 runs; existed before this round) | `testTimeout: 20_000` in `vite.config.ts`. Assertion failures still fail. Two lazy-route tests remain load-sensitive (see the table above). | 4/4 green runs on a quiet machine |

### Local staging validation (what was run)

```bash
docker compose build && docker compose up -d          # base compose; ports from .env (55432/8002/8085)
curl localhost:8085/healthz                            # ok
curl localhost:8085/api/v1/health/ready                # {"status":"ok","database":"ok"}
curl -I localhost:8085/                                # CSP, X-Frame-Options DENY, nosniff present
# smoke script (throwaway account, deleted afterwards): register; /ai/status = groq/openai/gpt-oss-120b,
# tools=true, semantic_search=false; chat → 503 naming GROQ_API_KEY; create task, event, note, transaction,
# skill and automation; global search; dashboard; notifications
docker compose restart db backend                      # then: the task and note are still there
```

Earlier results (Phase 2 and 3) follow for history.

> **Update (Phase 3):** see [REAL_WORLD_VALIDATION.md](REAL_WORLD_VALIDATION.md) for the latest results: backend
> 111 tests (provider transport, real SMTP delivery, ZIP bombs, antivirus, JWT/CORS/SQLi added), cross-browser and
> device E2E (Firefox, WebKit, Android, iPad), load tests and a recovery drill. The tables below describe Phase 2.

Run on 2026-12-19 (Windows 11 dev machine, Python 3.12.6, Node 26, PostgreSQL 16 + pgvector in Docker,
Microsoft Edge for browser tests). All results below were produced by actually running the suites.

## Phase 2 summary

| Suite | Tool | Result |
| --- | --- | --- |
| Backend unit + integration (real PostgreSQL, Alembic-migrated) | pytest | **91 passed** |
| Backend static checks | ruff check, ruff format --check, mypy --strict | clean |
| Migration drift | `alembic check` | no differences; `0002` upgrade → downgrade → upgrade verified with Phase 1 data preserved |
| Frontend unit + component | Vitest + Testing Library (jsdom) | **42 passed** |
| Frontend static checks | `tsc -b`, oxlint | 0 type errors, 0 lint errors (12 advisory React-compiler warnings) |
| Production build | `vite build` | succeeds; module pages are separate lazy chunks |
| Browser end-to-end (dev servers) | Playwright + Edge | **9 passed** (7 workflows + 2 responsive) |
| Browser end-to-end (Docker production stack: nginx + CSP + 2 uvicorn workers) | Playwright + Edge | **9 passed** |
| OCR in the Docker image | manual script through nginx | "Invoice total 4520 rupees" read back correctly |
| SMTP transport (real `SmtpEmailSender`) | local aiosmtpd server | message delivered with correct recipient and subject |
| Database backup/restore | `pg_dump -Fc` → `pg_restore` into a scratch DB | users, tasks, `vector` extension and migration version restored |

Phase 1 baseline before this work: backend 18 passed, frontend 14 passed. All Phase 1 tests still pass
(some frontend expectations were updated because "planned module" placeholders were replaced by real modules).

## Backend tests by file

| File | Tests | Covers |
| --- | --- | --- |
| test_auth.py (P1) | 9 | registration, login, refresh rotation and reuse detection, password change/reset, sessions |
| test_health.py (P1) | 2 | liveness and readiness |
| test_isolation.py (P1) | 1 | Phase 1 records, search, dashboard and export isolated per user |
| test_records.py (P1) | 6 | task lifecycle, expenses, notes/search, reminders scanner, settings validation, pagination |
| test_recurrence.py | 8 | daily/weekly/monthly(clamping)/yearly rules; next instance created exactly once across complete/reopen/complete and scheduler runs; catch-up job; reminder moves with instance |
| test_tasks_projects.py | 4 | views (My Day, upcoming, important, archived), filters, sorting, overview; statuses, duplicate, reopen; project progress and cross-user FK rejection; focus sessions and stats |
| test_calendar.py | 4 | weekly event stays at 09:00 New York across the DST change; all-day, excluded occurrence, tasks on calendar, task link, validation; isolation; event reminder sent once |
| test_notifications.py | 6 | dedupe, per-type preferences, task reminder + deadline scanners idempotent, Phase 1 reminders, email sent/failed/retried with history, no email without SMTP, notification center actions |
| test_vault_documents.py | 10 | notes folders/tags/archive + index refresh, idea conversion, bookmarks validation/isolation, upload and extraction for TXT/PDF/DOCX/XLSX, search inside documents, upload validation (type, magic bytes, fake DOCX, empty, SVG, size), path traversal (3 cases), download/preview headers + isolation + file deletion, images without OCR |
| test_ai.py | 9 | AI optional and never faked; chat, history, rename, delete, usage; SSE streaming and stream errors; consent gate, citations, embeddings only with consent and cleared on revoke; document-restricted conversations + prompt-injection fencing; actions proposed → confirm (edited) / dismiss / no replay; quick capture, document assist, prioritisation; AI rate limit |
| test_learning_finance.py | 7 | skills/goals/plans/sessions, spaced revisions idempotent, overview; FK ownership; study reminders; career pipeline, interviews, follow-ups, question practice; transactions, categories, reports, `/expenses` compatibility; budget alerts at 80/100% once; subscriptions reminder/advance/mark-paid |
| test_search_briefing_automation.py | 7 | universal search across modules + partial words + isolation; semantic search; daily briefing + dismiss + weekly review; scheduled briefing once; schedule automation runs once per slot; task-due automation + manual run + validation; full scheduler tick |
| test_backup_restore.py | 6 | CSV exports + formula escaping; JSON/ZIP backup and restore into another account with FK remapping and files; same-account restore never overwrites, copies mode; validation errors and preferences; Phase 1 export restore; account deletion removes rows and files |
| test_security.py | 5 | login rate limit, security headers, auth required on every new collection, cross-user 404s, secrets never exposed |
| test_workflows.py | 7 | the seven Phase 2 workflows through the HTTP API |

## Frontend tests

| File | Tests | Covers |
| --- | --- | --- |
| test/app.test.tsx | 9 | auth guards, dashboard empty states, sidebar navigation across all modules, login/register validation and errors, theme switching, Quick Add keyboard flow |
| test/modules.test.tsx | 20 | My Day (quick task, editor with recurrence/reminder, projects), calendar views, assistant not-configured and consent states, vault tabs + bookmark validation, finance transaction validation and submission, tools (word counter, JSON, calculator), automation templates, settings data + honest email status, Quick Add event + AI interpretation with review before save, notifications/briefing/learning empty states, mobile bottom bar |
| features/tools/tools.test.ts | 9 | calculator parser (and rejection of non-arithmetic), text stats, case conversion, cleaning, UTF-8 Base64, JSON, units, date differences |
| utils/format.test.ts (P1) | 4 | date/money/time-zone helpers |

## Browser end-to-end (`frontend/e2e`)

| Test | Steps verified |
| --- | --- |
| 1 | register → create task (Quick Add) → add reminder in the editor → complete → Home shows "1 of 1 done" |
| 2 | create note → upload TXT → Ctrl+K search "rent" finds the document → opens with extracted text → Assistant shows "AI isn't set up" |
| 3 | create task → calendar event linked to it → appears in calendar upcoming list and on Home |
| 4 | income + 2 expenses → overall budget → "90% used", overview totals and category report |
| 5 | learning goal → completed 45-min session → overview shows 45 minutes and the goal |
| 6 | repeating daily task → complete, undo, complete → exactly one instance in Upcoming (tomorrow) |
| 7 | download JSON backup → new account → upload → preview ("Different account") → restore → task present |
| responsive ×2 | 15 pages at 390×844 and 820×1180: no horizontal overflow; bottom bar and Quick Add reachable |

Issues found and fixed by these tests: My Day overflowed by 46px on phones; nginx dropped security headers on
the app shell (Phase 1 bug); study-plan sessions didn't inherit the plan's skill; editable install failed in
`pip install -e .` (Phase 1 packaging bug).

## Not tested / limitations

- **Live Gemini calls**: no API key was available. AI behaviour is tested with a deterministic fake provider that
  exercises the same code paths (prompting, streaming, retrieval, actions, errors). Response quality of the real
  model is not verified.
- **Real email to an inbox**: SMTP delivery was verified only against a local SMTP server; no external
  provider was used.
- **OCR** is verified in the Docker image only (this Windows host has no Tesseract).
- **Browser coverage**: Chromium-based Edge only; Firefox/Safari not run. Phone/tablet checks use viewport
  emulation, not physical devices.
- **Load/performance**: no load testing was done.
