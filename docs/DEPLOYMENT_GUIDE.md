# Deployment guide

LifeOS runs anywhere Docker runs. Cloud deployment is optional; nothing here provisions paid infrastructure.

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

```bash
cp .env.example .env    # then edit as below
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```

Required `.env` changes:

| Variable | Value |
| --- | --- |
| `SECRET_KEY` | long random value (the app refuses the default in production) |
| `POSTGRES_PASSWORD` (and `DATABASE_URL` if used outside Compose) | strong password |
| `APP_BASE_URL` | public `https://` URL (used in password-reset emails) |
| `CORS_ORIGINS` | your public origin |

The prod override sets `ENVIRONMENT=production` (disables API docs), JSON logs, `COOKIE_SECURE=true`,
2 uvicorn workers, restart policies, and removes the public PostgreSQL and API ports (the API is reached
through nginx at `/api`).

**Put HTTPS in front** of the frontend port, for example with Caddy:

```
lifeos.example.com {
  reverse_proxy localhost:8080
}
```

Then uncomment the HSTS line in `frontend/security-headers.conf` and rebuild the frontend.

### Optional integrations

| Feature | Configure | Without it |
| --- | --- | --- |
| AI assistant, quick-capture parsing, semantic search | `GEMINI_API_KEY` (optionally `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`) | AI pages explain it isn't configured; everything else works |
| Email notifications, password-reset emails | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`/`SMTP_SSL` | notifications stay in-app; reset tokens are logged in development only |
| OCR for images | included in the image (`INSTALL_OCR=true`); set `OCR_ENABLED=false` to turn off | images are stored but not text-searchable |
| Error monitoring | `SENTRY_DSN` and add `sentry-sdk` to `backend/requirements.txt` | errors are logged as structured events |

### Health checks

- Backend: `GET /api/v1/health` (liveness) and `/api/v1/health/ready` (database reachable), used by the Docker `HEALTHCHECK`.
- Frontend: `GET /healthz`.

### Logs

`docker compose logs -f backend` — one JSON line per request (`request_id`, path, status, duration) plus
`scheduler_tick` summaries and warnings such as `email_delivery_failed`.

### Scaling notes

The in-process scheduler takes a PostgreSQL advisory lock, so several workers/replicas are safe. Rate limits are
per process; with multiple replicas, add proxy-level limits or a shared store.

## 3. Backups

Two complementary mechanisms:

**User-level** (Settings → Data & backup): JSON or ZIP (with files) backup per user, CSV exports, and a
validated restore with preview. See `DATABASE_DESIGN.md#backup-format`.

**Operator-level** (whole database + files):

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

The dump/restore round trip was tested (row counts, `vector` extension and `alembic_version` preserved).
Keep backups encrypted and off the server; they contain private data.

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
