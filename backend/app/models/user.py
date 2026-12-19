"""User account and per-user configuration."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    preferences: Mapped["UserPreferences"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", lazy="joined"
    )
    settings: Mapped["UserSettings"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", lazy="joined"
    )


class UserPreferences(TimestampMixin, Base):
    """Appearance and locale preferences (one row per user)."""

    __tablename__ = "user_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    theme: Mapped[str] = mapped_column(String(10), default="system", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    date_format: Mapped[str] = mapped_column(String(20), default="MMM d, yyyy", nullable=False)
    time_format: Mapped[str] = mapped_column(String(3), default="12h", nullable=False)
    week_starts_on: Mapped[str] = mapped_column(String(6), default="monday", nullable=False)
    default_currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    hidden_dashboard_widgets: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    user: Mapped[User] = relationship(back_populates="preferences")


class UserSettings(TimestampMixin, Base):
    """Notification and privacy settings (one row per user)."""

    __tablename__ = "user_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    notify_in_app: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notify_reminders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_weekly_summary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    privacy_store_search_history: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    privacy_ai_use_personal_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Phase 2: per-type notification switches and briefing schedule
    notify_tasks: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_events: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_deadlines: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_subscriptions: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_budget: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_study: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_career: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    notify_automations: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    briefing_daily_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    briefing_time: Mapped[str] = mapped_column(String(5), default="08:00", server_default="08:00", nullable=False)
    weekly_review_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    weekly_review_day: Mapped[int] = mapped_column(Integer, default=6, server_default="6", nullable=False)  # Mon=0

    user: Mapped[User] = relationship(back_populates="settings")
