"""Calendar events."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.productivity import owner_column


class CalendarEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A timed event stores UTC instants plus the IANA zone it was created in, so recurring
    occurrences keep their wall-clock time across daylight-saving changes. An all-day event
    stores inclusive dates instead."""

    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_user_start", "user_id", "start_at"),
        Index("ix_events_user_start_date", "user_id", "start_date"),
        CheckConstraint(
            "(all_day AND start_date IS NOT NULL AND end_date IS NOT NULL AND end_date >= start_date) OR "
            "(NOT all_day AND start_at IS NOT NULL AND end_at IS NOT NULL AND end_at >= start_at)",
            name="time_shape",
        ),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(300))
    color: Mapped[str | None] = mapped_column(String(20))
    all_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    recurrence: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    excluded_dates: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    reminder_minutes: Mapped[int | None] = mapped_column(Integer)
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )
