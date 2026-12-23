"""Application settings loaded from environment variables."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# .env files are found relative to this file, not the current directory, so `uvicorn`, `alembic` and
# scripts read the same settings whether they start in the repo root or in backend/. The repo-root
# .env is the documented one; backend/.env (optional) overrides it. Real environment variables
# (Docker Compose, CI, tests) take precedence over both.
_BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILES = (_BACKEND_DIR.parent / ".env", _BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LifeOS"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://lifeos:lifeos@localhost:5432/lifeos"
    # Connections per API worker process (pool + overflow). Keep total under Postgres max_connections.
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=200)

    # Security
    secret_key: str = Field(default="change-me-in-development-only-please-32b", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    password_reset_expire_minutes: int = 30
    refresh_cookie_name: str = "lifeos_refresh"
    cookie_secure: bool = False

    # Comma-separated in the environment, e.g. "http://localhost:5173,http://localhost:8080"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Public URL of the web app, used in email links
    app_base_url: str = "http://localhost:8080"

    # Storage
    storage_backend: Literal["local"] = "local"
    local_storage_path: str = "./storage"
    max_upload_mb: int = Field(default=25, ge=1, le=500)
    user_storage_quota_mb: int = Field(default=2048, ge=10)
    max_restore_mb: int = Field(default=200, ge=1)

    # AI (optional: the app starts without a key). Groq is the default chat provider.
    ai_provider: Literal["groq", "gemini", "none"] = "groq"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # Reasoning effort for gpt-oss models: low keeps replies fast and cheap.
    groq_reasoning_effort: Literal["low", "medium", "high"] = "low"
    # Groq has no embeddings API. "auto" embeds with the chat provider when it can (Gemini),
    # otherwise semantic search is off and keyword search is used. "gemini" needs GEMINI_API_KEY.
    embedding_provider: Literal["auto", "gemini", "none"] = "auto"
    # Gemini: optional, only used when AI_PROVIDER=gemini or EMBEDDING_PROVIDER=gemini
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    ai_timeout_seconds: float = 60.0
    ai_max_retries: int = Field(default=2, ge=0, le=5)
    ai_max_document_chars: int = 120_000
    ai_requests_per_minute: int = 20

    # Optional antivirus scanning of uploads (ClamAV clamd, e.g. the `antivirus` compose profile)
    clamav_host: str | None = None
    clamav_port: int = 3310
    clamav_timeout_seconds: float = 30.0
    clamav_fail_open: bool = False

    # Optional OCR for images (needs the tesseract binary on PATH)
    ocr_enabled: bool = True

    # Email (optional: notifications stay in-app when SMTP is not configured)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    smtp_timeout_seconds: float = 15.0

    # Background scheduler (reminders, notifications, automations, indexing)
    reminder_scanner_enabled: bool = True
    reminder_scan_interval_seconds: int = 60

    # Per-process rate limiting (use a shared store such as Redis for multi-instance setups)
    rate_limit_enabled: bool = True

    log_level: str = "INFO"
    log_json: bool = False
    # Optional error monitoring (requires `pip install sentry-sdk`)
    sentry_dsn: str | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, v: object) -> object:
        # Hosted Postgres (Render, Heroku-style) hands out postgres:// or postgresql:// URLs, which
        # SQLAlchemy maps to psycopg2. Only psycopg 3 is installed, so name that driver explicitly.
        if isinstance(v, str):
            v = v.strip()
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix) :]
        return v

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, v: object) -> object:
        if isinstance(v, str) and not v.startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @field_validator("secret_key", mode="before")
    @classmethod
    def blank_secret_key_uses_default(cls, v: object) -> object:
        # A blank SECRET_KEY= line means "not set here": the secret file (or, in development, the
        # default) applies. Production still refuses the default.
        if isinstance(v, str) and not v.strip():
            return "change-me-in-development-only-please-32b"
        return v

    @field_validator("groq_api_key", "gemini_api_key", mode="before")
    @classmethod
    def blank_key_is_none(cls, v: object) -> object:
        return v.strip() or None if isinstance(v, str) else v

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)


# Secrets that may be supplied as files (Docker/Compose secrets) instead of environment variables.
# A file is used only when the variable is unset or blank, e.g. /run/secrets/groq_api_key.
SECRET_FILE_FIELDS = ("groq_api_key", "gemini_api_key", "smtp_password", "secret_key")
SECRETS_DIR = os.environ.get("LIFEOS_SECRETS_DIR", "/run/secrets")


def _read_secret(name: str) -> str | None:
    try:
        value = (Path(SECRETS_DIR) / name).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def _apply_secret_files(settings: Settings) -> None:
    # The database password can come from /run/secrets/postgres_password (the same file the
    # postgres image reads via POSTGRES_PASSWORD_FILE); it fills in a DATABASE_URL without one.
    db_password = _read_secret("postgres_password")
    if db_password:
        from sqlalchemy.engine import make_url

        url = make_url(settings.database_url)
        if not url.password:
            settings.database_url = url.set(password=db_password).render_as_string(hide_password=False)
    for name in SECRET_FILE_FIELDS:
        current = getattr(settings, name)
        if name == "secret_key" and not str(current).startswith("change-me"):
            continue
        if name != "secret_key" and current:
            continue
        value = _read_secret(name)
        if value:
            setattr(settings, name, value)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    _apply_secret_files(settings)
    # The default key is public (it is in this repository), so tokens signed with it can be forged.
    # Refuse it in production and on a hosting platform even when ENVIRONMENT was forgotten
    # (Render sets RENDER=true in every service).
    if settings.secret_key.startswith("change-me") and (settings.is_production or is_hosted()):
        raise RuntimeError("SECRET_KEY must be set to a strong random value in production")
    return settings


def is_hosted() -> bool:
    """True when running on a hosting platform that identifies itself (currently Render)."""
    return os.environ.get("RENDER", "").lower() == "true"
