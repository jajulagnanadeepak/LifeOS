# Environment setup

All configuration comes from environment variables. In development they're read from `.env` in the repo root;
Docker Compose passes the same file to the backend. Copy the template and never commit the result:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # → SECRET_KEY
```

## Required

| Variable | Example | Notes |
| --- | --- | --- |
| `SECRET_KEY` | 64 random characters | Signs tokens. Production refuses the default. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `lifeos` / strong / `lifeos` | Used by the `db` container and to build the backend's `DATABASE_URL` in Compose |
| `DATABASE_URL` | `postgresql+psycopg://lifeos:…@localhost:5432/lifeos` | Only when the backend runs outside Docker |

## AI: Groq (optional)

| Variable | Default | Notes |
| --- | --- | --- |
| `AI_PROVIDER` | `groq` | `groq`, `gemini` or `none` |
| `GROQ_API_KEY` | empty | From https://console.groq.com/keys. In production leave it blank and use `secrets/groq_api_key`. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Verified as a production Groq model with tools and strict JSON |
| `GROQ_REASONING_EFFORT` | `low` | `low`, `medium` or `high` |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Leave as is |
| `AI_TIMEOUT_SECONDS` | `60` | Per request |
| `AI_MAX_RETRIES` | `2` | For 429, 498 and 5xx responses and network errors |
| `AI_REQUESTS_PER_MINUTE` | `20` | Per user |
| `EMBEDDING_PROVIDER` | `auto` | Groq has no embeddings. `auto` means keyword search with Groq. `gemini` needs `GEMINI_API_KEY`. |
| `GEMINI_API_KEY` / `GEMINI_MODEL` / `GEMINI_EMBEDDING_MODEL` | empty | **Not needed** with Groq. Only for `AI_PROVIDER=gemini` or `EMBEDDING_PROVIDER=gemini`. |

Without a key, the assistant shows "AI isn't set up on this server" and everything else works.

## Web, cookies and URLs

| Variable | Development | Production |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `production` (set by `docker-compose.prod.yml`) |
| `COOKIE_SECURE` | `false` | `true` (set by the prod overlay) |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:8080` | `https://your-domain` |
| `APP_BASE_URL` | `http://localhost:8080` | `https://your-domain` |
| `LIFEOS_DOMAIN` | unused | Domain Caddy gets a certificate for |
| `PORT` | unused (8000) | Port uvicorn binds in the container; Render uses `10000` |
| `DATABASE_URL` | `postgresql+psycopg://...` | Render's `postgresql://` internal URL works unchanged (driver added automatically) |
| `WEB_PORT` / `API_PORT` / `POSTGRES_PORT` | `8080` / `8000` / `5432` | Ignored by the prod overlay (only Caddy publishes ports) |

## Other optional settings

`SMTP_*` (email), `CLAMAV_HOST` / `CLAMAV_PORT` / `CLAMAV_FAIL_OPEN` (antivirus), `OCR_ENABLED` / `INSTALL_OCR`,
`MAX_UPLOAD_MB`, `USER_STORAGE_QUOTA_MB`, `MAX_RESTORE_MB`, `DB_POOL_SIZE` / `DB_MAX_OVERFLOW`,
`REMINDER_SCANNER_ENABLED` / `REMINDER_SCAN_INTERVAL_SECONDS`, `RATE_LIMIT_ENABLED`, `LOG_LEVEL` / `LOG_JSON`,
`SENTRY_DSN`. See `.env.example` for defaults and comments.

## Secret files (Docker secrets)

When one of these variables is blank, the backend reads the file of the same name from `/run/secrets` (or
`LIFEOS_SECRETS_DIR`): `groq_api_key`, `gemini_api_key`, `smtp_password`, and `secret_key` (used while the
variable is blank or still the development default). `postgres_password` supplies the password for a
`DATABASE_URL` that has none. `docker-compose.prod.yml` mounts `postgres_password`, `secret_key`, `groq_api_key`
and `smtp_password`, and the `db` container reads the same `postgres_password` via `POSTGRES_PASSWORD_FILE`.

```bash
scripts/init-secrets.sh                        # generates the DB password and SECRET_KEY; creates empty key files
printf '%s' 'gsk_...' > secrets/groq_api_key   # dir 700, files 644 (containers read them as non-root users)
```

The production `.env` holds non-secret settings only; the template is `deploy/env.production.example`.

## Tests

Backend tests use `TEST_DATABASE_URL` (default `postgresql+psycopg://lifeos:lifeos@localhost:5432/lifeos_test`).
They force `AI_PROVIDER=groq` with no key, so no real AI call is made. A `GROQ_API_KEY` in the shell is moved
aside and used only by the opt-in live test, `tests/test_groq_live.py`.
