# Testing report

Run on 2026-12-19 (Windows 11 dev machine, Python 3.12.6, Node 26, PostgreSQL 16 + pgvector in Docker,
Microsoft Edge for browser tests). All results below were produced by actually running the suites.

## Summary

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
