# Deployment guide

LifeOS runs anywhere Docker runs. Cloud deployment is optional; nothing here provisions paid infrastructure.

Two supported targets: **Vercel (frontend) + Render (backend and PostgreSQL)**, described first, or a single
Docker server (sections 1-2).

## Vercel (frontend) + Render (backend and PostgreSQL)

The browser only talks to the Vercel domain. `frontend/vercel.json` proxies `/api/*` to the Render backend, so
the httpOnly refresh cookie (`SameSite=Strict`) and the CSP (`connect-src 'self'`) work without cross-site
cookies or CORS. The Groq key exists only in the Render backend's environment.

### Order of operations

1. **Render PostgreSQL**: create a database (PostgreSQL 16 or later, the region you will use for the backend).
   Copy its **internal** URL (`postgresql://USER:PASSWORD@HOST:5432/DB`). The backend rewrites
   `postgres://`/`postgresql://` to the psycopg 3 driver itself, so paste it unchanged. pgvector is supported on
   Render PostgreSQL 13+; the migrations run `CREATE EXTENSION IF NOT EXISTS vector`.
2. *(Optional, only to move the original data)* restore the dump **before** the backend's first start, from a
   machine with PostgreSQL 16+ client tools, using the database's **external** URL:
   ```bash
   (cd backups && sha256sum -c lifeos-original-*.sha256)
   pg_restore --no-owner --no-acl --exit-on-error -d "$RENDER_EXTERNAL_DATABASE_URL" backups/lifeos-original-db-*.dump
   ```
   The dump includes `alembic_version`, so the backend's migration step is then a no-op.
3. **Render web service** (backend): New > Web Service > this repository.
   - Language/runtime: **Docker**. Root directory: `backend`. Dockerfile path: `./Dockerfile`.
   - Health check path: `/api/v1/health/ready`.
   - Start command: leave empty. The image runs `alembic upgrade head`, then uvicorn on `$PORT`.
     (Migrations run at container start, so no pre-deploy command is needed; that feature is paid-only.)
   - Instance type: see "Plan limits" below. Uploaded files need a **persistent disk** mounted at
     `/app/storage` (paid instance types only).
   - Environment variables: the table below.
4. Note the backend URL (`https://<service>.onrender.com`) and check `https://<service>.onrender.com/api/v1/health/ready`.
5. **Check `frontend/vercel.json`**: the `/api/:path*` rewrite destination must be your Render host
   (currently `https://lifeos-uux7.onrender.com/api/:path*`). If you recreate the Render service under another
   name, update it, commit and push: Vercel rewrites cannot read environment variables.
6. **Vercel project**: Add New > Project > this repository.
   - Root directory: `frontend`. Framework preset: Vite (set by `vercel.json`).
   - Install command `npm ci`, build command `npm run build`, output directory `dist` (all set by `vercel.json`).
   - Node.js version: 22.x or later (Vite 8 needs 20.19+).
   - Environment variables: **none are required**. Leave `VITE_API_BASE_URL` unset so the app calls `/api/v1`
     through the proxy. Never put `GROQ_API_KEY` (or any secret) in Vercel: every `VITE_*` value is compiled into
     the public JavaScript bundle.
7. Set `CORS_ORIGINS` and `APP_BASE_URL` on Render to the final Vercel URL and redeploy the backend.
8. Verify (section "After deploying").

### Render backend environment variables

| Variable | Value | Secret |
| --- | --- | --- |
| `ENVIRONMENT` | `production` (API docs off; the default `SECRET_KEY` is refused) | |
| `SECRET_KEY` | 48+ random characters: `python -c "import secrets; print(secrets.token_urlsafe(48))"` or Render's "Generate" | yes |
| `DATABASE_URL` | Render PostgreSQL **internal** URL | yes |
| `PORT` | `10000` (Render's default; the image falls back to 8000 under Compose) | |
| `WEB_CONCURRENCY` | `1` on 512 MB instances, `2` from 2 GB | |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `5` (keep workers x (pool + overflow) under the database's connection limit) | |
| `COOKIE_SECURE` | `true` | |
| `CORS_ORIGINS` | `https://<project>.vercel.app` (plus a custom domain if you add one; never `*`) | |
| `APP_BASE_URL` | `https://<project>.vercel.app` (used in password-reset emails) | |
| `AI_PROVIDER` | `groq` | |
| `GROQ_API_KEY` | key from https://console.groq.com/keys | yes |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | |
| `GROQ_REASONING_EFFORT` | `low` | |
| `EMBEDDING_PROVIDER` | `none` (Groq has no embeddings API; search is keyword-based) | |
| `LOCAL_STORAGE_PATH` | `/app/storage` (the disk mount path) | |
| `LOG_JSON` / `LOG_LEVEL` | `true` / `INFO` | |
| `REMINDER_SCANNER_ENABLED` | `true` | |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | optional, for email; `SMTP_PASSWORD` is secret | yes |

Instead of environment variables, secrets can be Render **Secret Files** (`groq_api_key`, `secret_key`,
`smtp_password`): set `LIFEOS_SECRETS_DIR=/etc/secrets`. `INSTALL_OCR` (default `true`) is passed to the
Docker build as a build argument; never put secrets in build arguments.

### Vercel environment variables

None. The API URL is the rewrite destination in `frontend/vercel.json`, not an environment variable
(Vercel rewrites cannot read environment variables). `VITE_API_BASE_URL` exists only for a cross-origin setup,
which breaks the `SameSite=Strict` refresh cookie, so don't use it with Render.

### Migrations

- Automatic: every backend start runs `alembic upgrade head` before serving (see `backend/Dockerfile`).
- Before an upgrade that changes the schema, back up the database first:
  `pg_dump -Fc -d "$RENDER_EXTERNAL_DATABASE_URL" -f lifeos-$(date +%Y%m%d).dump`.
- Never run `alembic downgrade` against production.

### After deploying

```bash
curl -fsS https://<project>.vercel.app/api/v1/health/ready        # through the Vercel proxy
curl -sI  https://<project>.vercel.app/ | grep -i -E "content-security-policy|strict-transport"
# Groq end to end (registers a throwaway user and deletes it; never prints the key):
cd backend && .venv/Scripts/python ../scripts/verify_groq.py --base https://<project>.vercel.app/api/v1   # .venv/bin/python on Linux/macOS
```

Then sign in, refresh the page (the refresh cookie must keep you signed in), upload a document, redeploy the
backend, and check the document is still there (this proves the disk is mounted and writable).

### Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Login page shows "An error occurred with this application."; `/api/...` on the Vercel domain returns 502 with `X-Vercel-Error: DNS_HOSTNAME_NOT_FOUND` | The rewrite in `frontend/vercel.json` points at a host that doesn't exist (e.g. the `.invalid` placeholder) | Set the destination to the Render host, push, let Vercel redeploy |
| Render log shows `startup environment=development` (and `hosted_without_production_mode`); `/api/docs` is public | `ENVIRONMENT` not set on Render | Set the variables in the table above, then Manual Deploy |
| Backend exits with `SECRET_KEY must be set to a strong random value in production` | `SECRET_KEY` missing on Render (the default key is refused on Render even in development mode) | Set `SECRET_KEY` |
| `GET https://<service>.onrender.com/` returns 404 | Expected: the API lives under `/api/v1` | Use `/api/v1/health/ready` for checks |
| Signed out after every page refresh | Requests go to Render directly (e.g. `VITE_API_BASE_URL` set) so the `SameSite=Strict` cookie is cross-site | Unset `VITE_API_BASE_URL` in Vercel and redeploy |

### Plan limits that affect LifeOS (Render docs, December 2026; check before choosing)

- **Free web service**: no persistent disk, so uploaded documents, notes attachments and restores are lost on
  every deploy or restart. It also spins down after 15 minutes idle (about a minute to wake), and while it is
  asleep the in-process scheduler does not send reminders. Use it only for a trial.
- **Free PostgreSQL**: expires 30 days after creation (deleted after a 14-day grace period), 1 GB. Don't keep
  real data on it.
- **A disk** prevents zero-downtime deploys and scaling beyond one instance. One instance is what LifeOS expects:
  rate limiting is per process.
- Vercel proxies the AI stream (SSE) and uploads; check a long AI reply and a large backup restore
  (`MAX_RESTORE_MB`) on a preview deployment.

## 1. Local (Docker, everything included)

```bash
cp .env.example .env
# Set a real secret:  python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up --build -d
# Web app: http://localhost:8080   API docs: http://localhost:8000/api/docs
```

Migrations run automatically when the backend starts. Ports can be changed in `.env` with `WEB_PORT`,
`API_PORT` and `POSTGRES_PORT` (useful if another project already uses 8080/8000/5432).

## 2. Production (single server)

Docker Compose is the deployment architecture: PostgreSQL 16 with pgvector, the FastAPI backend, nginx serving the
web app and proxying `/api`, and **Caddy** for HTTPS. Caddy is the only service with public ports.

### 2.1 Staging first

Validate on a staging host or locally before production:

1. `docker compose config --quiet` (base file) and
   `docker compose -f docker-compose.yml -f docker-compose.prod.yml config --quiet` (prod overlay; needs
   `LIFEOS_DOMAIN` and `secrets/groq_api_key` to exist).
2. `docker compose up --build -d` with the base file, then check `/healthz`, `/api/v1/health/ready`, the
   security headers, and a login and create flow (see TESTING_REPORT.md, "Local staging validation").
3. With a key: `scripts/verify_groq.py --base http://<staging>/api/v1`.

### 2.2 Server setup and first deployment (with the original data)

Prerequisites: a Linux VM (2 vCPU, 4 GB RAM, 40+ GB disk; Ubuntu 24.04 LTS) with Docker Engine and the
Compose plugin, a domain whose DNS A/AAAA record points at the server, and only ports 22, 80 and 443 open in
the provider firewall. Nothing in this repository provisions cloud resources.

```bash
# 1. Code and configuration (non-secret)
git clone https://github.com/<you>/LifeOS.git /opt/lifeos && cd /opt/lifeos
cp deploy/env.production.example .env && chmod 600 .env      # edit LIFEOS_DOMAIN, APP_BASE_URL, CORS_ORIGINS, SMTP_*

# 2. Secrets (generated on the server; never committed, never in .env)
scripts/init-secrets.sh                                       # postgres_password, secret_key (random); groq_api_key, smtp_password (empty)
printf '%s' 'gsk_...' > secrets/groq_api_key                  # Groq key; leave empty to run without AI
printf '%s' '...'     > secrets/smtp_password                 # only if SMTP is enabled

# 3. Validate before starting anything
C="docker compose -f docker-compose.yml -f docker-compose.prod.yml"
$C config --quiet
docker run --rm -e LIFEOS_DOMAIN="$(grep ^LIFEOS_DOMAIN= .env | cut -d= -f2)" -v "$PWD/deploy/Caddyfile:/etc/caddy/Caddyfile:ro" \
  caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile

# 4. Database first, then restore the original data into the empty volume
$C up -d db                                                   # initialises the DB with secrets/postgres_password
scp <laptop>:backups/lifeos-original-*.{dump,tar.gz,sha256} /opt/lifeos/backups/   # copy over an encrypted channel
(cd backups && sha256sum -c lifeos-original-*.sha256)         # both files: OK
$C exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' < backups/lifeos-original-db-*.dump
$C run --rm --no-deps -T --entrypoint sh backend -c 'tar -C /app/storage -xzf -' < backups/lifeos-original-storage-*.tar.gz

# 5. Everything else (backend runs `alembic upgrade head`; Caddy obtains the certificate)
$C up -d --build
$C ps                                                         # db, backend, frontend, proxy: healthy
curl -fsS https://$LIFEOS_DOMAIN/api/v1/health/ready         # {"status":"ok","database":"ok"}

# 6. Groq: one real authenticated request (prints PASS/FAIL, never the key)
$C exec backend python - <<'PY'
from app.services.ai.provider import get_ai_provider, ChatMessage
p = get_ai_provider(); print(p.name, p.model, "models ok:", p.model in p.list_models())
print(p.generate([ChatMessage("user", "Reply with exactly: pong")], temperature=0).text)
PY

# 7. Backups
crontab -e   # 15 3 * * *  cd /opt/lifeos && scripts/backup.sh /var/backups/lifeos >> /var/log/lifeos-backup.log 2>&1
```

Users keep their passwords (Argon2 hashes are in the dump). Because `SECRET_KEY` is new, everyone signs in again
once. This restore sequence was rehearsed locally on 2026-12-23. The database was initialised from the
password secret, the backend ran in production mode with secrets from `/run/secrets`, and all 39 tables'
row counts, 12 users, the records and the document's SHA-256 matched (see TESTING_REPORT.md).

**Secrets** (`secrets/`, gitignored, mounted read-only at `/run/secrets/<name>`):

| File | Used by | Notes |
| --- | --- | --- |
| `postgres_password` | db (`POSTGRES_PASSWORD_FILE`), backend (added to `DATABASE_URL`) | Applied **only when the volume is first created**. To rotate it: `ALTER ROLE lifeos PASSWORD '...'`, then update the file and recreate the backend. |
| `secret_key` | backend | Signs tokens. Rotating it signs everyone out. |
| `groq_api_key` | backend | Empty means AI is off. Rotate by editing the file, then `$C up -d --force-recreate backend`. |
| `smtp_password` | backend | Empty means no SMTP authentication |

Permissions: `secrets/` is `700`, so other host users can't open it. The files are `644`, because Compose
bind-mounts them with their host permissions and the containers read them as non-root users (postgres is
UID 999, the backend UID 1000). The secret variables in the prod overlay are forced blank, so a stray value
in `.env` can't override the files.

What the prod overlay sets: `ENVIRONMENT=production` (API docs disabled, default `SECRET_KEY` refused), JSON logs,
`COOKIE_SECURE=true`, 2 uvicorn workers, `restart: unless-stopped` everywhere, log rotation (10 MB × 5), health
checks on all four services, and published ports **only** on Caddy (80/443 TCP, 443 UDP). PostgreSQL, the API
and nginx are reachable only inside the Compose network. Caddy adds HSTS and flushes Server-Sent Events.

### Cost estimate (December 2026, verify on the provider's page before buying)

| Item | Option | Approx. per month |
| --- | --- | --- |
| VM, 2 vCPU / 4 GB | Hetzner Cloud CX22 | about €4.5–5 (prices changed in April 2026) |
| | DigitalOcean Basic Droplet | about $24 |
| | AWS Lightsail Medium (with IPv4) | about $24 |
| Provider snapshots/backups (optional) | about 20% of the VM price | €1 to $5 |
| Domain | .com or similar | about $1 ($10–15 a year) |
| Off-site backup storage | object storage, under 1 GB | under $1 |
| Groq `openai/gpt-oss-120b` | $0.33 / $0.71 per million input/output tokens | about $1.5 for 20 assistant turns a day, about $7 for 100 a day |
| TLS certificates | Let's Encrypt via Caddy | $0 |

The total for a personal instance is about **$8–15 a month on Hetzner**, or about **$27–35 on DigitalOcean or
Lightsail**. The optional ClamAV profile needs about 1–2 GB more RAM, so use an 8 GB VM if you enable it.

### 2.3 Restart and recovery

| Situation | Command |
| --- | --- |
| Status / health | `docker compose -f docker-compose.yml -f docker-compose.prod.yml ps` |
| Logs | `... logs -f backend` (JSON lines), `... logs -f proxy` (access log) |
| Restart one service | `... restart backend` |
| After a host reboot | automatic (`restart: unless-stopped`; the Docker service must be enabled) |
| Rotate the Groq key | write the new key to `secrets/groq_api_key`, then `... up -d --force-recreate backend` |
| Roll back an upgrade | `git checkout <previous tag>` then `... up --build -d`; restore the pre-upgrade backup if a migration must be undone |

### Optional integrations

| Feature | Configure | Without it |
| --- | --- | --- |
| AI assistant, quick-capture parsing, AI helpers | `AI_PROVIDER=groq` plus `GROQ_API_KEY` or `secrets/groq_api_key` (see GROQ_INTEGRATION.md) | AI pages explain it isn't configured; everything else works |
| Semantic (embedding) search | `EMBEDDING_PROVIDER=gemini` + `GEMINI_API_KEY` (Groq has no embeddings) | keyword (full-text) search |
| Email notifications, password-reset emails | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`/`SMTP_SSL` | notifications stay in-app; reset tokens are logged in development only |
| OCR for images | included in the image (`INSTALL_OCR=true`); set `OCR_ENABLED=false` to turn off | images are stored but not text-searchable |
| Error monitoring | `SENTRY_DSN` and add `sentry-sdk` to `backend/requirements.txt` | errors are logged as structured events |
| Antivirus for uploads | `docker compose --profile antivirus up -d`, then `CLAMAV_HOST=clamav` (fails closed; `CLAMAV_FAIL_OPEN=true` to accept uploads while the scanner is down) | uploads are validated (type, content, size, ZIP-bomb limits) but not virus-scanned |

### Health checks

- Backend: `GET /api/v1/health` (liveness) and `/api/v1/health/ready` (database reachable), used by the Docker `HEALTHCHECK`.
- Frontend: `GET /healthz`.

### Logs

`docker compose logs -f backend` — one JSON line per request (`request_id`, path, status, duration) plus
`scheduler_tick` summaries and warnings such as `email_delivery_failed`.

### Scaling notes

The in-process scheduler takes a PostgreSQL advisory lock, so several workers/replicas are safe. Rate limits are
per process; with multiple replicas, add proxy-level limits or a shared store.

The API is CPU-bound under load. `WEB_CONCURRENCY` sets uvicorn workers (default 2; ~1 per CPU core is a good
start). Each worker opens up to `DB_POOL_SIZE + DB_MAX_OVERFLOW` (default 10 + 20) PostgreSQL connections; keep
`workers × 30` below `max_connections` (100). Measured on a shared 12-CPU Docker Desktop VM with a heavy seeded
user: 2 workers ≈ 32 req/s, 4 workers ≈ 53 req/s at 40 concurrent users (see REAL_WORLD_VALIDATION.md).

nginx compresses text assets with gzip (the stock image doesn't); JS/CSS on first load shrink from ~900 KB to ~270 KB.

## 3. Backups

Two complementary mechanisms:

**User-level** (Settings → Data & backup): JSON or ZIP (with files) backup per user, CSV exports, and a
validated restore with preview. See `DATABASE_DESIGN.md#backup-format`.

**Operator-level** (whole database + files). With the prod stack, use the scripts:

```bash
scripts/backup.sh /var/backups/lifeos      # DB dump + storage tarball, files mode 600, keeps 14 days
# cron: 15 3 * * *  cd /opt/lifeos && scripts/backup.sh /var/backups/lifeos >> /var/log/lifeos-backup.log 2>&1
scripts/restore.sh <db.dump> <storage.tar.gz>   # replaces live data after typing RESTORE; rehearse with the runbook below first
```

Copy backups off the server and encrypt them (for example `restic` or `rclone` with encryption).
Manual equivalents:

```bash
# Database (custom format, compressed)
docker compose exec -T db pg_dump -U lifeos -Fc lifeos > backups/lifeos-$(date +%F).dump    # or: make backup-db
# Uploaded files (named volume "storage")
docker run --rm -v lifeos_storage:/data -v "$PWD/backups":/out alpine tar czf /out/storage-$(date +%F).tgz -C /data .
```

Restore into a fresh stack:

```bash
docker compose up -d db
docker compose exec -T db createdb -U lifeos lifeos_restored
docker compose exec -T db pg_restore -U lifeos -d lifeos_restored < backups/lifeos-2026-12-19.dump
docker run --rm -v lifeos_storage:/data -v "$PWD/backups":/in alpine sh -c "cd /data && tar xzf /in/storage-2026-12-19.tgz"
# Point POSTGRES_DB / DATABASE_URL at the restored database, then: docker compose up -d
```

The dump/restore round trip was tested (row counts, `vector` extension and `alembic_version` preserved), and a
full recovery drill was run: database restored into an isolated database, storage volume restored into a new
volume, an API container started on the restored copy, a user logged in and a document downloaded with a matching
SHA-256. Keep backups encrypted and off the server; they contain private data.

### Recovery runbook (disaster recovery)

1. **Never restore over the live database.** Restore into a new database name first (`createdb lifeos_restored`).
2. `pg_restore -d lifeos_restored --no-owner <dump>`; compare row counts of `users`, `tasks`, `documents` with
   expectations and check `select version_num from alembic_version`.
3. Restore files into a **new** volume (`docker volume create lifeos_storage_restored`, untar into it).
4. Start a throwaway API container on the restored DB + volume (different port), log in, open a document.
5. Only then switch: stop the stack, point `POSTGRES_DB`/`DATABASE_URL` and the `storage` volume at the restored
   copies (or rename databases), start the stack. Keep the old database until you're satisfied.
6. Migrations run automatically on start; a dump from an older version is upgraded by `alembic upgrade head`.

Recovery point objective = backup frequency (e.g. nightly `make backup-db` via cron + offsite copy). Typical
recovery time for a personal instance is minutes (the test dump restored in under a second).

## 4. Upgrading

```bash
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d   # runs `alembic upgrade head`
```

Take a database backup first. Migration `0002` renames `expenses` to `transactions` in place (data kept).

## 5. Running without Docker (development)

See `DEVELOPMENT_GUIDE.md`: Python 3.12 venv + `pip install -e ".[dev]"`, Node 22+, PostgreSQL 16 with pgvector,
`alembic upgrade head`, `uvicorn app.main:app --reload`, `npm run dev`.

## 6. Cloud (optional)

Any VM with Docker works (AWS Lightsail/EC2, GCP Compute Engine, Azure VM, a VPS). For managed PostgreSQL use one
that supports the `vector` extension (e.g. AWS RDS for PostgreSQL ≥ 15, Azure Flexible Server, Cloud SQL) and set
`DATABASE_URL`. Store `storage` on a persistent disk. No cloud resources were created as part of this work.
