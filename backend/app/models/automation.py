"""Automations, briefing dismissals and staged restore jobs."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.productivity import owner_column

TRIGGERS = ("schedule", "task_due", "subscription_due", "manual")
ACTIONS = ("create_notification", "create_task", "create_reminder", "generate_summary")


class Automation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "automations"
    __table_args__ = (
        Index("ix_automations_due", "enabled", "next_run_at"),
        CheckConstraint(f"trigger_type IN ({','.join(repr(t) for t in TRIGGERS)})", name="trigger"),
        CheckConstraint(f"action_type IN ({','.join(repr(a) for a in ACTIONS)})", name="action"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    trigger_type: Mapped[str] = mapped_column(String(20), nullable=False)
    trigger_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    action_type: Mapped[str] = mapped_column(String(24), nullable=False)
    action_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    run_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class AutomationRun(UUIDPrimaryKeyMixin, Base):
    """One execution. `(automation_id, run_key)` is unique, so a slot never runs twice."""

    __tablename__ = "automation_runs"
    __table_args__ = (
        Index("uq_automation_runs_key", "automation_id", "run_key", unique=True),
        CheckConstraint("status IN ('running','success','failed','skipped')", name="status"),
    )

    automation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("automations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = owner_column()
    run_key: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(8), default="running", nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BriefingDismissal(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "briefing_dismissals"
    __table_args__ = (Index("uq_briefing_dismissals", "user_id", "day", "item_key", unique=True),)

    user_id: Mapped[uuid.UUID] = owner_column()
    day: Mapped[date] = mapped_column(Date, nullable=False)
    item_key: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RestoreJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "restore_jobs"
    __table_args__ = (CheckConstraint("status IN ('staged','completed','failed','expired')", name="status"),)

    user_id: Mapped[uuid.UUID] = owner_column()
    status: Mapped[str] = mapped_column(String(10), default="staged", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    preview: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
