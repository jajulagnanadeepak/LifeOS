"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LifeOS"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://lifeos:lifeos@localhost:5432/lifeos"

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

    # AI (optional: the app starts without a key)
    ai_provider: Literal["gemini", "none"] = "gemini"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    ai_timeout_seconds: float = 60.0
    ai_max_retries: int = Field(default=2, ge=0, le=5)
    ai_max_document_chars: int = 120_000
    ai_requests_per_minute: int = 20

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

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, v: object) -> object:
        if isinstance(v, str) and not v.startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.secret_key.startswith("change-me"):
        raise RuntimeError("SECRET_KEY must be set to a strong random value in production")
    return settings
