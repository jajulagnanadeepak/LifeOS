import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import OptionalStr, ORMModel, RecurrenceRule, RequiredStr
from app.schemas.user import validate_timezone


class _EventFields(BaseModel):
    description: str | None = Field(default=None, max_length=10_000)
    location: OptionalStr = Field(default=None, max_length=300)
    color: str | None = Field(default=None, max_length=20)
    recurrence: RecurrenceRule | None = None
    reminder_minutes: int | None = Field(default=None, ge=0, le=10_080)
    task_id: uuid.UUID | None = None


def _check_shape(m: "EventCreate | EventUpdate", partial: bool) -> None:
    for name in ("start_at", "end_at"):
        v = getattr(m, name)
        if v is not None and v.tzinfo is None:
            raise ValueError("start_at and end_at must include a timezone offset")
    if m.start_at and m.end_at and m.end_at < m.start_at:
        raise ValueError("The event must end after it starts")
    if m.start_date and m.end_date and m.end_date < m.start_date:
        raise ValueError("The end date must be on or after the start date")
    if partial:
        return
    if m.all_day and not m.start_date:
        raise ValueError("All-day events need start_date")
    if not m.all_day and not (m.start_at and m.end_at):
        raise ValueError("Timed events need start_at and end_at")


class EventCreate(_EventFields):
    title: RequiredStr = Field(max_length=300)
    all_day: bool = False
    start_at: datetime | None = None
    end_at: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    timezone: str | None = Field(default=None, max_length=64)

    _tz = field_validator("timezone")(lambda v: None if v is None else validate_timezone(v))

    @model_validator(mode="after")
    def shape(self) -> "EventCreate":
        if self.all_day and self.start_date and not self.end_date:
            self.end_date = self.start_date
        _check_shape(self, partial=False)
        return self


class EventUpdate(_EventFields):
    title: RequiredStr | None = Field(default=None, max_length=300)
    all_day: bool | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    timezone: str | None = Field(default=None, max_length=64)

    _tz = field_validator("timezone")(lambda v: None if v is None else validate_timezone(v))

    @model_validator(mode="after")
    def shape(self) -> "EventUpdate":
        _check_shape(self, partial=True)
        return self


class EventRead(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    location: str | None
    color: str | None
    all_day: bool
    start_at: datetime | None
    end_at: datetime | None
    start_date: date | None
    end_date: date | None
    timezone: str
    recurrence: RecurrenceRule | None
    excluded_dates: list[str]
    reminder_minutes: int | None
    task_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CalendarItem(BaseModel):
    """One occurrence on the calendar: an event occurrence or a task with a due date."""

    id: str
    type: Literal["event", "task"]
    source_id: uuid.UUID
    title: str
    all_day: bool
    start: str  # ISO date (all-day) or ISO date-time (UTC)
    end: str
    occurrence_date: date
    is_recurring: bool = False
    color: str | None = None
    location: str | None = None
    description: str | None = None
    task_id: uuid.UUID | None = None
    completed: bool = False
