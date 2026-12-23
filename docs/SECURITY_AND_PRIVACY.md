# Security and privacy

## Audit summary

| Area | Status | How |
| --- | --- | --- |
| Authentication | ✅ | Argon2id password hashes; 15-min JWT access tokens kept in memory; rotating refresh tokens (hashed, httpOnly, `SameSite=Strict`, path-scoped) with reuse detection; session list and per-session sign-out. |
| CSRF | ✅ | State-changing API calls need the bearer token (not a cookie). The refresh cookie is `SameSite=Strict` and only accepted by `/auth/refresh` and `/auth/logout`. |
| Authorization / isolation | ✅ | Every query filters by `user_id`; other users' ids return 404; foreign keys in request bodies are ownership-checked (`check_owned_refs`). Covered by isolation tests on every module. |
| Rate limiting | ✅ (per process) | login 10/min/IP, register 10/h, reset 5/15 min, uploads 60/min, tools 30/min, AI 20/min/user. Use a shared store if you run several instances. |
| File uploads | ✅ | Extension allow-list **and** content sniffing (magic bytes, ZIP structure for DOCX/XLSX, UTF-8 for text); SVG/HTML rejected; size limit enforced while streaming; per-user quota; SHA-256 recorded; **ZIP decompression-bomb limits** (≤250 MB expanded, ≤200:1 per entry, ≤10k entries) on uploads, tools and restore ZIPs; optional **ClamAV** scanning (fail-closed). |
| File storage | ✅ | Outside the web root under `users/<id>/documents/<uuid>`; the original name never reaches the path (path traversal tested); `LocalStorage` refuses keys that resolve outside its root. |
| Downloads | ✅ | Authenticated streaming endpoint only; `attachment` by default; inline only for PDF/images/plain text; text served as `text/plain`; `Content-Security-Policy: sandbox`, `nosniff`, `no-store`. The SPA fetches files as blobs; nothing is publicly reachable. |
| SQL injection | ✅ | SQLAlchemy parameters everywhere; LIKE wildcards escaped; FTS via `websearch_to_tsquery` (parameterised). |
| XSS | ✅ | React escaping; Markdown rendered with raw HTML disabled and links restricted to http(s)/mailto/relative; strict CSP in nginx (`script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`). |
| CORS | ✅ | Explicit origin list (`CORS_ORIGINS`); production serves the SPA and API on one origin. |
| Security headers | ✅ | API: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store`. Web: same plus CSP and Permissions-Policy on every response (fixed an nginx header-inheritance gap from Phase 1). HSTS is sent by Caddy in production (`deploy/Caddyfile`). |
| CSV injection | ✅ | Cells starting with `= + - @` are prefixed with `'` in CSV exports (tested). |
| SSRF | ✅ | The server never fetches user-supplied URLs (bookmarks keep the host name as default title). |
| Template injection | ✅ | Automation templates use a fixed placeholder allow-list, not `str.format`. |
| AI | ✅ | Groq key server-side only (env or Docker secret; tested not to leak); lookup tools are read-only and user-scoped; personal data only with explicit consent; untrusted content fenced; actions require confirmation; no code execution. |
| Secrets | ✅ | All secrets from environment; `.env` git-ignored; production refuses the default `SECRET_KEY`. |
| Logging | ✅ | Structured logs with request ids; passwords, tokens, document contents and AI prompts are not logged (the dev-only reset token log is disabled when SMTP is configured or in production). |
| Audit trail | ✅ | Register/login/logout/failed login, password changes and resets, uploads, deletions, exports, backups, restore staging and completion, AI action execution, AI consent changes. |
| Backups | ✅ | User backups are downloaded by the user only; staged restore files are deleted after completion or cancel and expire after 2 h. |
| Data rights | ✅ | Export (JSON, ZIP, CSV), restore, and account deletion (password + typed confirmation; deletes rows and files). |
| Error monitoring | ✅ optional | `SENTRY_DSN` + `sentry-sdk`; `send_default_pii=False`. |

## Privacy behaviour users can see

- AI never sees personal data unless the user enables **Settings → Privacy & AI → Use my data with AI**, and the
  assistant shows a consent card explaining what is sent.
- Email is used only for notifications the user switched on and for password resets. No marketing email exists.
- Browser notifications are opt-in per device and ask for permission first.
- Recent searches are stored only in the browser and can be turned off.

## Known limitations / recommendations

- Rate limits are in memory per process; with several API instances use a shared limiter (e.g. Redis) or a proxy-level limit.
- Virus scanning is optional (ClamAV profile). For a single-user deployment the risk is low: files are private,
  never executed, and only PDFs, images and plain text are displayed inline (sandboxed). Enable it for shared or
  multi-user deployments, or if downloaded files are opened on other machines.
- Encryption at rest depends on the host disk/volume; enable disk encryption for the database and storage volumes.
- Run behind HTTPS and set `COOKIE_SECURE=true` (done by `docker-compose.prod.yml`) and enable HSTS.
