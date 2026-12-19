"""Tasks, projects, notes, reminders, focus sessions and money records.

Every table carries a non-null `user_id` foreign key: ownership is enforced in the
repository layer, which always filters by the authenticated user's id.
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


def owner_column() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


_owner = owner_column  # Phase 1 name


TASK_STATUSES = ("not_started", "in_progress", "completed", "archived")


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_user_status", "user_id", "status"),
        CheckConstraint("status IN ('active','on_hold','completed','archived')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(20), default="indigo", nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="active", nullable=False)
    deadline: Mapped[date | None] = mapped_column(Date)


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_user_due", "user_id", "due_date"),
        Index("ix_tasks_user_completed", "user_id", "completed_at"),
        Index("ix_tasks_user_status", "user_id", "status"),
        Index("ix_tasks_remind_pending", "remind_at", postgresql_where=text("reminder_notified_at IS NULL")),
        # One instance per series and due date: recurrence generation is idempotent.
        Index(
            "uq_tasks_series_due",
            "series_id",
            "due_date",
            unique=True,
            postgresql_where=text("series_id IS NOT NULL"),
        ),
        CheckConstraint("priority IN ('low','medium','high')", name="priority"),
        CheckConstraint("status IN ('not_started','in_progress','completed','archived')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(6), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="not_started", nullable=False)
    category: Mapped[str | None] = mapped_column(String(60))
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    due_date: Mapped[date | None] = mapped_column(Date)
    due_time: Mapped[time | None] = mapped_column(Time)
    remind_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reminder_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recurrence: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    series_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Note(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Notes and quick-captured ideas (kind = 'note' | 'idea'). Content is Markdown."""

    __tablename__ = "notes"
    __table_args__ = (
        Index("ix_notes_user_updated", "user_id", "updated_at"),
        CheckConstraint("kind IN ('note','idea')", name="kind"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    kind: Mapped[str] = mapped_column(String(10), default="note", nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    folder: Mapped[str | None] = mapped_column(String(100))
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    # Idea fields (null for notes)
    status: Mapped[str | None] = mapped_column(String(12))
    priority: Mapped[str | None] = mapped_column(String(6))
    category: Mapped[str | None] = mapped_column(String(60))
    converted_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL")
    )
    converted_project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL")
    )


class Reminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reminders"
    __table_args__ = (Index("ix_reminders_user_remind_at", "user_id", "remind_at"),)

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FocusSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "focus_sessions"
    __table_args__ = (
        Index("ix_focus_sessions_user_started", "user_id", "started_at"),
        CheckConstraint("kind IN ('focus','short_break','long_break')", name="kind"),
        CheckConstraint("duration_seconds >= 0", name="duration_nonneg"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(12), default="focus", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    planned_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class Transaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Income and expense records (Phase 1 `expenses`, renamed in migration 0002)."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_user_spent_on", "user_id", "spent_on"),
        Index(
            "uq_transactions_subscription_date",
            "subscription_id",
            "spent_on",
            unique=True,
            postgresql_where=text("subscription_id IS NOT NULL"),
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("kind IN ('expense','income')", name="kind"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    kind: Mapped[str] = mapped_column(String(7), default="expense", nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="other", nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    spent_on: Mapped[date] = mapped_column(Date, nullable=False)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="SET NULL")
    )


Expense = Transaction  # Phase 1 name, kept for the /expenses compatibility API
