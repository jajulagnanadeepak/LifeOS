# Real-world validation (Phase 3)

Date: 2026-12-19 · Repository: `main` @ `8c2603b` (matches `origin/main`) plus the uncommitted Phase 3 changes listed
below · Environment: Windows 11, Python 3.12.6, Node 26, Docker Desktop (WSL2, 12 vCPU shared with other running
projects), PostgreSQL 16 + pgvector.

Everything below marked ✅ was actually executed. Items that could not be executed are marked ⛔ with the reason.
Isolated databases (`lifeos_test`, `lifeos_e2e`, `lifeos_perf`, a temporary `lifeos_recovery_test`) and throwaway
containers were used; the `lifeos` dev database was only read (for `pg_dump`).

## 1. Repository, configuration and CI

| Check | Result |
| --- | --- |
| Git status / remote | ✅ clean tree, `main` = `origin/main` = `8c2603b` (github.com/jajulagnanadeepak/LifeOS) |
| GitHub Actions on the pushed commit | ✅ run 50447528228: backend 1m31s, frontend 50s, e2e (Linux Chromium) 2m46s, all green |
| CI annotations | ⚠ actions on deprecated Node 20 → **fixed**: `checkout`/`setup-python`/`setup-node` bumped to v7 (verified `runs.using: node24`) · 12 advisory React lint warnings → **fixed** (0 remaining) |
| Dev compose (`docker compose config`) | ✅ valid; images build; stack healthy |
| Prod override | ✅ file reviewed (no public DB/API ports, secure cookies, JSON logs); ⛔ not started in this session (prod-stack commands are restricted by the session's safety rules) |
| `.env` | ✅ ignored by git; dev placeholders only; `GEMINI_API_KEY` and `SMTP_*` empty at the time of testing |
| Local CI-equivalent run | ✅ backend 111 passed, ruff + format + mypy --strict clean, `alembic check` no drift · frontend 42 passed, tsc clean, oxlint 0 warnings, build OK |

## 2. Gemini integration

| Check | Result |
| --- | --- |
| Live call with a real key (chat, streaming, persistence, RAG + citations, task proposal, confirmation, quick capture, document assist) | ⛔ **not executed: no `GEMINI_API_KEY` was available.** `scripts/verify_gemini.py` runs all of these against a running API as soon as a key is added (≈10 requests). |
| Live call with an invalid key | ✅ real request to `generativelanguage.googleapis.com`: Google returned `400 API key not valid`; LifeOS maps it to `ai_provider_error` "rejected the API key. Check GEMINI_API_KEY" (message improved during this phase) |
| Real `GeminiProvider` HTTP code against a Gemini-shaped local server (new `test_gemini_provider.py`, 9 tests) | ✅ request body/roles/system prompt/JSON-schema config; key sent in `x-goog-api-key` header, never in the URL; usage tokens parsed; 429/503 retried with backoff then success; persistent 429 → `ai_rate_limited`; long `Retry-After` not waited on; 400/403 not retried; timeout → `ai_timeout`; safety block and empty answers rejected; SSE stream parsed incl. CRLF framing and final usage; stream error status; embeddings request (task type, 768 dims) and dimension validation |
| Assistant logic (consent gate, RAG with citations, injection fencing, proposed actions, confirm/dismiss/no replay, streaming endpoint, persistence) | ✅ 9 tests with a deterministic fake provider (Phase 2) |
| No API key | ✅ every AI endpoint returns 503 `ai_not_configured`; UI shows setup instructions; browser E2E confirms; nothing stored as an answer |

## 3. Email

| Check | Result |
| --- | --- |
| Real external email | ⛔ **not executed: no SMTP credentials were provided** and no recipient was confirmed. |
| Real `SmtpEmailSender` → local SMTP server (new `test_email_delivery.py`) | ✅ due reminder and task reminder → notifications → 2 emails delivered with correct recipient, subject and body; re-running jobs sends nothing twice; delivery rows `sent` |
| Password-reset email | ✅ delivered with a reset link; unknown address gets the same response and no email |
| Unreachable SMTP | ✅ attempts recorded with the error, retried, marked `failed` after 3 attempts; in-app notification still delivered |
| **Issue found & fixed** | An SMTP outage made every queued email wait for the full timeout (15 s × up to 50 per tick) → could stall the scheduler for minutes. The batch now stops at the first connection-level failure; the rest retry next tick (test added). |

## 4. Devices and browsers (Playwright)

| Project | Engine | Tests | Result |
| --- | --- | --- | --- |
| desktop-chromium | Microsoft Edge (installed) | 7 workflows + 5-viewport sweep | ✅ 12/12 |
| desktop-firefox | Playwright Firefox | same | ✅ 12/12 |
| desktop-webkit | Playwright WebKit (Safari's engine) | same | ✅ 12/12 |
| android | Pixel 7 emulation (touch, mobile UA, 412×915) | touch nav, Quick Add, task sheet, More menu, calendar create + month view, document upload/preview, finance chart | ✅ 2/2 |
| tablet | iPad (gen 7) emulation on WebKit | same | ✅ 12/12 |
| Viewport sweep | 360×740, 390×844, 820×1180, 1024×768, 1920×1080 × 15 pages | no horizontal overflow; nav + Quick Add reachable | ✅ 5/5 |

**Issue found & fixed:** on short phone screens, dialogs (e.g. *New event*) were positioned at 12 vh but sized to
the full screen height, so the bottom (including the Save button) could not be reached. Dialogs now start near
the top on phones and are sized to fit; the device test asserts every modal fits inside the viewport.

⛔ Not executed: physical Android phones, Apple Safari on macOS/iOS (WebKit is the same engine but not the same
browser), real touch hardware. Emulation covers layout, touch events and mobile user agent only.

## 5. Security review

| Area | Result |
| --- | --- |
| Authentication | ✅ forged `alg:none`, tampered, wrong-key, expired, refresh-type and malformed tokens all rejected (new test); refresh rotation + reuse detection (Phase 1 tests); login rate limit |
| Authorization / isolation | ✅ cross-user ids → 404 on every module; FK ownership checks; search, RAG, dashboard, export isolation (existing tests) |
| SQL injection | ✅ injection strings in search and task filters are inert (new test) |
| CORS | ✅ unknown origins receive no `Access-Control-Allow-Origin` (new test) |
| Uploads | **Issue found & fixed:** a 0.34 MB DOCX expanding to 315 MB was accepted; extraction pushed the API container from ~450 MB to 831 MB (a 25 MB version could exhaust memory). Added ZIP-bomb limits to uploads, Tools and restore ZIPs; such files are now rejected with `unsafe_archive` (test added). |
| Downloads | ✅ auth required, attachment by default, sandbox CSP, text served as plain text (existing tests) |
| Virus scanning | Evaluated: low risk for a single-user instance (private files, never executed, only PDFs/images/plain text displayed inline, sandboxed). **Added** optional ClamAV integration (compose profile `antivirus`, fail-closed, tested with a clamd-protocol server). Observation: Windows Defender on this host quarantined the EICAR test file on write; LifeOS now returns a clear 400 instead of a 500 in that case. ⛔ The real ClamAV container was not run (1–2 GB RAM for signatures). |
| Secrets | ✅ AI key never in responses (test) or URLs (test); `.env` git-ignored; reset tokens only logged in development without SMTP |
| AI permissions | ✅ personal data only with consent; consent revocation deletes embeddings; document scope ownership-checked (tests) |
| Account deletion | ✅ rows and files removed, tokens invalid afterwards (test) |
| Backup/restore | ✅ never overwrites; FK remapping; staged + expiring; drill below |
| nginx headers | ✅ CSP and security headers on every response (fixed in Phase 2) |

## 6. Performance (isolated `lifeos_perf`: 1 heavy user with 3,000 tasks, 1,000 notes, 2,500 transactions, 300 events (25 recurring), 40 documents, ~4,700 search chunks; plus 20 light users)

**Query counts / latency (in-process, warm, heavy user)** — no N+1 patterns: 2–21 queries per request.

| Endpoint | Queries | Median before | Median after |
| --- | --- | --- | --- |
| dashboard | 11 → 8 | 17 ms | ≈ 17–28 ms |
| tasks My Day / overview / projects / notes / documents / transactions | 2–6 | 9–17 ms | — |
| calendar 6-week range (incl. recurring + task dates, 360 KB) | 3 | 30 ms | — |
| learning overview / briefing daily / weekly | 11–14 | 35–63 ms | — |
| **universal search** | 15–21 | **408–537 ms** | **121–133 ms** |
| **CSV export, 3,000 tasks** | 3 | **2,868 ms** | **229 ms** |
| full JSON backup (5.8 MB) | 27 | 523 ms | — |

Fixes: search re-tokenised every note body on every query → note bodies now matched through the already
GIN-indexed `knowledge_chunks` (3.4–4.4× faster); CSV streamed one network write per row → 500-row chunks (12.5×);
dashboard's four task counts merged into one `FILTER` query; DB pool made configurable (`DB_POOL_SIZE`/`DB_MAX_OVERFLOW`).
**Data gap found & fixed:** Phase 1 notes were never added to the search/RAG index; a new idempotent scheduler job
indexes any note without chunks (test added).

**Load tests** (closed loop, think time 0.2–0.8 s, mixed reads/writes incl. search, dashboard, calendar, task create/complete):

| Setup | Users | Throughput | p50 | p95 | p99 | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| Windows uvicorn, 2 workers | 40 | 50.7 req/s | 128 ms | 776 ms | 1,552 ms | 1 transport error / 3,089 |
| Linux container, 2 workers | 40 | 32.1 req/s | 297 ms | 1,510 ms | 2,291 ms | 0 / 1,954 |
| Linux container, 4 workers | 40 | 52.6 req/s | 143 ms | 657 ms | 1,227 ms | 0 / 3,195 |
| Linux container, 4 workers (10 heavy users) | 10 | 17.2 req/s | 45 ms | 218 ms | 414 ms | 0 / 785 |

Under load the API is CPU-bound (≈267 % CPU for 2 workers, database ≈100 %); throughput scales with workers. The
Docker VM was shared with other projects' containers, so absolute numbers are conservative. A single person
generates well under 1 request/second, so a personal instance has large headroom.

**Large documents (Linux container):** 25.6 MB text file uploaded in 0.33 s, text extracted (capped at 2 M
characters by design), searchable (70 ms), downloaded byte-identical in 0.19 s; 500-page PDF extracted (all 500
pages); 26 MB file rejected with 413; API memory stayed ≈450 MB for 4 workers.

**Mobile load (Pixel 7 emulation, 4× CPU throttling, 1.6 Mbps / 150 ms):** first load 3.6 s (FCP 2.9 s),
register → dashboard 3.2 s, dashboard → calendar (lazy chunk) 2.3 s, cached reload of My Day 3.4 s.
**Issue found & fixed:** nginx served JS/CSS uncompressed (stock config has gzip off). Gzip is now enabled for text
assets (never for the AI event stream); first-load JS+CSS shrink from ~898 KB to ~271 KB (−70 %); a duplicate
`Cache-Control` header on assets was removed.

## 7. Backup and recovery

| Check | Result |
| --- | --- |
| `pg_dump -Fc` of the dev DB (read-only) | ✅ 0.6 s |
| Restore into an isolated database | ✅ users/tasks/notes/documents/transactions/knowledge_chunks/alembic_version counts identical |
| Storage volume backup → restore into a new volume | ✅ files restored |
| Functional recovery | ✅ throwaway API container on the restored DB + volume: login 200, dashboard 200, search finds content, document downloaded with SHA-256 equal to the DB record |
| Clean-up | ✅ temporary DB, volume, container and dump files removed; `lifeos` untouched |
| Runbook | ✅ documented in DEPLOYMENT_GUIDE.md → "Recovery runbook" |

## 8. Changes made in this phase (uncommitted, not pushed)

- Backend: invalid-key message; email batch stops on outage; search uses chunk index for note bodies; note
  backfill job; batched CSV streaming; merged dashboard counts; configurable DB pool; ZIP-bomb protection;
  optional ClamAV scanning; handling of host-quarantined uploads.
- Frontend: dialog sizing on phones; lint-warning refactors (helpers moved to `utils`, clock state for timers,
  `useWatch`, derived loading/dirty state) with no behaviour change.
- Ops: nginx gzip + cache header; ClamAV compose profile; CI actions v7; `.env.example` additions.
- Tests: +20 backend tests (provider transport, SMTP delivery, ZIP bombs, antivirus, JWT/CORS/SQLi, note backfill);
  Playwright projects for Firefox, WebKit, Android and iPad, a device spec, a 5-viewport sweep.
- Tools: `scripts/verify_gemini.py`, `scripts/perf/{seed,profile_endpoints,load_test}.py`.

## 9. Final test totals (final code, all executed)

| Suite | Result |
| --- | --- |
| Backend pytest (real PostgreSQL) | **111 passed** (91 Phase 2 + 20 new) |
| Backend static | ruff, ruff format, mypy --strict clean; `alembic check` no drift |
| Frontend Vitest | **42 passed**; tsc clean; oxlint 0 warnings / 0 errors; production build OK |
| Playwright browser matrix | **40 passed** in 13.1 min: desktop Edge, Firefox and WebKit × (7 workflows + 5-viewport sweep) = 36, Android Pixel 7 = 2, iPad = 2 |
| GitHub Actions (pushed commit `8c2603b`) | green (backend, frontend, e2e); the Phase 3 changes are not pushed, so CI has not run on them yet |

## 10. Remaining risks

1. **Live Gemini behaviour is unverified** (quality, latency, real rate limits, streaming through nginx). Run
   `scripts/verify_gemini.py` with a key before relying on the assistant.
2. **Real email delivery is unverified** (provider auth, spam filtering, TLS settings). Send a test notification
   after configuring SMTP.
3. No physical-device or Apple Safari testing.
4. Rate limiting is per process; behind several replicas use a shared store.
5. ClamAV integration tested only against a protocol-compatible fake.
6. Mobile cold start (~3.6 s on throttled 4G) could improve with route-level preloading.
7. The production compose override was reviewed but not started in this session.

## 11. Production-readiness assessment

**Ready for a single-user or small private self-hosted deployment** (behind HTTPS, with nightly backups), with AI and
email treated as **beta until their live checks pass**. Core features, isolation, security controls, backups and
recovery, cross-browser behaviour and performance at personal scale were verified by executed tests. Not yet
ready for a public multi-tenant service without: live AI/email verification, a shared rate limiter, enabled
antivirus, external monitoring, and real-device testing.
