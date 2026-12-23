# Security audit (Groq integration round, 2026-12-23)

Scope: the whole repository, with a focus on the changes for Groq and production deployment. Method: code review,
the automated security tests (`test_security.py`, `test_isolation.py`, auth, upload and AI tests), a check
against the running Docker stack, dependency audits, and a secret scan. The full control list is in
[SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md). This file records the current state.

| Area | Result | Evidence |
| --- | --- | --- |
| Authentication | PASS | Argon2id hashes. 15-minute JWT access tokens. Rotating refresh tokens with reuse detection. Forged, expired and wrong-type tokens rejected (`test_security`, `test_auth`). |
| Session management | PASS | Refresh cookie: `httpOnly`, `SameSite=Strict`, path-scoped, `Secure` in production. Session list and revoke. |
| Password hashing | PASS | argon2-cffi `PasswordHasher` (`app/core/security.py`) |
| Authorization and user isolation | PASS | Every query filters by `user_id`. Other users' IDs return 404 on every collection (`test_security`, `test_isolation`). **New:** AI tools take the user ID from the server, never from the model. A test shows another user's task never reaches the model. |
| API rate limiting | PASS (per process) | login 10/min, register 10/h, AI 20/min/user (`AI_REQUESTS_PER_MINUTE`). Groq 429/498 are also handled. Limits are in memory per worker: with `WEB_CONCURRENCY=2` the effective limit is up to 2×. |
| Input validation | PASS | Pydantic schemas on every endpoint. AI action proposals are validated against strict schemas twice (when proposed and when confirmed). Tool arguments are validated. |
| File uploads | PASS | Allow-list plus magic-byte sniffing, size and quota limits, ZIP-bomb limits, path-traversal tests, optional ClamAV (fail-closed) |
| SQL injection | PASS | SQLAlchemy bound parameters. LIKE escaped (including the new `list_tasks` tool). FTS via `websearch_to_tsquery`. |
| XSS | PASS | React escaping. Markdown without raw HTML. CSP `script-src 'self'` checked live on the stack. |
| CSRF | PASS | Mutations need the bearer header. The cookie is only accepted by `/auth/refresh` and `/auth/logout`, with SameSite=Strict. |
| Secure headers | PASS | Checked live: CSP, `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy, Permissions-Policy. HSTS added by Caddy in production. |
| Secret management | PASS | Groq key is server-side only: CSP `connect-src 'self'`, and the built bundle was scanned with no key found. Status endpoints were tested not to leak `GROQ_API_KEY` or `GEMINI_API_KEY`. In production **every** credential is a Compose secret file (`postgres_password`, `secret_key`, `groq_api_key`, `smtp_password` under `/run/secrets`). None is in an env var, an image or a committed file. The prod overlay forces the matching variables blank. The rendered prod config was checked and contains no secret value. `.env` and `secrets/` are gitignored. No real-looking keys in committable files (pattern scan). |
| Logging | PASS | `ai_usage` logs counts only. Provider errors log status and code, never the key, the prompt or the response. |
| Prompt injection | PASS (mitigated) | Untrusted data (snapshot, passages, tool results) is fenced in `<data>` and cleaned. The model can't execute anything. Writes need user confirmation. |
| AI consent | PASS | Personal and document modes and all tools need `privacy_ai_use_personal_data`. Tools re-check it on every call. |
| Backup protection | PASS | User backups are downloaded only by their owner. `scripts/backup.sh` writes files with `umask 077`. The docs require off-server, encrypted copies. |
| Dependencies (npm) | PASS | `npm audit`: 0 vulnerabilities |
| Dependencies (Python) | PASS with accepted risk | `pip-audit`: Pillow 13.0.0 **CVE-2026-137940**, a crash (DoS) in `ImageMath` integer divide/modulo. LifeOS doesn't use `ImageMath` (it only uses `Image.open` for OCR), and no fixed version exists yet. Upgrade Pillow when one is released. |

## Residual risks and recommendations

1. **Rate limits are per process.** For several replicas, add a shared limiter (for example Redis) or limits in Caddy.
2. **Encryption at rest** depends on the host. Enable disk encryption for the Docker volumes.
3. **Live Groq behaviour was not verified** (no key). Run `scripts/verify_groq.py --direct` after configuring a key.
4. **Groq data handling:** in personal mode, task and event titles, finance summaries and document passages
   are sent to Groq. Users opt in through the consent setting. Review Groq's data retention terms for your account.
5. Proxy headers: uvicorn trusts `X-Forwarded-*` from any peer (`--forwarded-allow-ips='*'`). That's safe only
   because the backend has no public port in production. Keep it that way.
