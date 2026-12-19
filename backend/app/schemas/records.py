"""Schemas for tasks, projects, notes, reminders, focus sessions and money records."""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import OptionalStr, ORMModel, RecurrenceRule, RequiredStr, Tags, strip_required

Priority = Literal["low", "medium", "high"]
TaskStatus = Literal["not_started", "in_progress", "completed", "archived"]
_strip = strip_required  # Phase 1 name


def _aware(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is None:
        raise ValueError("Date-times must include a timezone offset")
    return v


# ---------------------------------------------------------------- projects
ProjectStatus = Literal["active", "on_hold", "completed", "archived"]


class ProjectCreate(BaseModel):
    name: RequiredStr = Field(max_length=200)
    description: OptionalStr = Field(default=None, max_length=10_000)
    color: str = Field(default="indigo", max_length=20)
    status: ProjectStatus = "active"
    deadline: date | None = None


class ProjectUpdate(BaseModel):
    name: RequiredStr | None = Field(default=None, max_length=200)
    description: OptionalStr = Field(default=None, max_length=10_000)
    color: str | None = Field(default=None, max_length=20)
    status: ProjectStatus | None = None
    deadline: date | None = None


class ProjectRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    color: str
    status: ProjectStatus
    deadline: date | None
    created_at: datetime
    updated_at: datetime
    task_count: int = 0
    completed_count: int = 0


# ---------------------------------------------------------------- tasks
class TaskCreate(BaseModel):
    title: RequiredStr = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)
    priority: Priority = "medium"
    status: TaskStatus = "not_started"
    category: OptionalStr = Field(default=None, max_length=60)
    tags: Tags = Field(default_factory=list)
    project_id: uuid.UUID | None = None
    due_date: date | None = None
    due_time: time | None = None
    remind_at: datetime | None = None
    recurrence: RecurrenceRule | None = None

    _aware = field_validator("remind_at")(_aware)

    @model_validator(mode="after")
    def recurrence_needs_due_date(self) -> "TaskCreate":
        if self.recurrence and not self.due_date:
            raise ValueError("A repeating task needs a due date")
        return self


class TaskUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)
    priority: Priority | None = None
    status: TaskStatus | None = None
    category: OptionalStr = Field(default=None, max_length=60)
    tags: Tags | None = None
    project_id: uuid.UUID | None = None
    due_date: date | None = None
    due_time: time | None = None
    remind_at: datetime | None = None
    recurrence: RecurrenceRule | None = None
    completed: bool | None = None  # Phase 1 shortcut for status=completed / not_started

    _aware = field_validator("remind_at")(_aware)


class TaskRead(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    priority: Priority
    status: TaskStatus
    category: str | None
    tags: list[str]
    project_id: uuid.UUID | None
    due_date: date | None
    due_time: time | None
    remind_at: datetime | None
    recurrence: RecurrenceRule | None
    series_id: uuid.UUID | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskOverview(BaseModel):
    today: date
    due_today: int
    completed_today: int
    overdue: int
    important: int
    upcoming_week: list[dict[str, object]]  # [{date, count}]


# ---------------------------------------------------------------- notes & ideas
IdeaStatus = Literal["new", "exploring", "planned", "done", "dropped"]


class NoteCreate(BaseModel):
    kind: Literal["note", "idea"] = "note"
    title: RequiredStr = Field(min_length=1, max_length=300)
    content: str = Field(default="", max_length=200_000)
    is_pinned: bool = False
    is_favorite: bool = False
    folder: OptionalStr = Field(default=None, max_length=100)
    tags: Tags = Field(default_factory=list)
    status: IdeaStatus | None = None
    priority: Priority | None = None
    category: OptionalStr = Field(default=None, max_length=60)


class NoteUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = Field(default=None, max_length=200_000)
    is_pinned: bool | None = None
    is_favorite: bool | None = None
    is_archived: bool | None = None
    folder: OptionalStr = Field(default=None, max_length=100)
    tags: Tags | None = None
    status: IdeaStatus | None = None
    priority: Priority | None = None
    category: OptionalStr = Field(default=None, max_length=60)


class NoteRead(ORMModel):
    id: uuid.UUID
    kind: Literal["note", "idea"]
    title: str
    content: str
    is_pinned: bool
    is_favorite: bool
    is_archived: bool
    folder: str | None
    tags: list[str]
    status: str | None
    priority: str | None
    category: str | None
    converted_task_id: uuid.UUID | None
    converted_project_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class IdeaConvert(BaseModel):
    to: Literal["task", "project"]


# ---------------------------------------------------------------- reminders
class ReminderCreate(BaseModel):
    title: RequiredStr = Field(min_length=1, max_length=300)
    notes: str | None = Field(default=None, max_length=5_000)
    remind_at: datetime

    @field_validator("remind_at")
    @classmethod
    def aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("remind_at must include a timezone offset")
        return v


class ReminderUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, min_length=1, max_length=300)
    notes: str | None = Field(default=None, max_length=5_000)
    remind_at: datetime | None = None
    is_done: bool | None = None

    _aware = field_validator("remind_at")(_aware)


class ReminderRead(ORMModel):
    id: uuid.UUID
    title: str
    notes: str | None
    remind_at: datetime
    is_done: bool
    created_at: datetime


# ---------------------------------------------------------------- focus
class FocusSessionCreate(BaseModel):
    task_id: uuid.UUID | None = None
    kind: Literal["focus", "short_break", "long_break"] = "focus"
    started_at: datetime
    ended_at: datetime
    planned_minutes: int = Field(ge=1, le=240)
    completed: bool = True
    notes: str | None = Field(default=None, max_length=2_000)
    complete_task: bool = False

    _aware = field_validator("started_at", "ended_at")(_aware)

    @model_validator(mode="after")
    def order(self) -> "FocusSessionCreate":
        if self.ended_at < self.started_at:
            raise ValueError("ended_at must be after started_at")
        if (self.ended_at - self.started_at).total_seconds() > 6 * 3600:
            raise ValueError("A session can last at most 6 hours")
        return self


class FocusSessionRead(ORMModel):
    id: uuid.UUID
    task_id: uuid.UUID | None
    kind: str
    started_at: datetime
    ended_at: datetime
    planned_minutes: int
    duration_seconds: int
    completed: bool
    notes: str | None
    created_at: datetime


class FocusStats(BaseModel):
    today_minutes: int
    week_minutes: int
    today_sessions: int
    week_sessions: int
    streak_days: int


# ---------------------------------------------------------------- money
DEFAULT_EXPENSE_CATEGORIES = [
    "food",
    "travel",
    "shopping",
    "bills",
    "education",
    "entertainment",
    "healthcare",
    "other",
]
DEFAULT_INCOME_CATEGORIES = ["salary", "freelance", "investments", "gifts", "refunds", "other"]
# Phase 1 categories stay valid for existing rows and the /expenses API.
ExpenseCategory = Literal[
    "general",
    "food",
    "transport",
    "housing",
    "utilities",
    "health",
    "shopping",
    "entertainment",
    "education",
    "travel",
    "other",
]
CATEGORY_PATTERN = r"^[a-z0-9][a-z0-9 _&-]{0,39}$"


class ExpenseCreate(BaseModel):
    description: RequiredStr = Field(min_length=1, max_length=300)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    category: ExpenseCategory = "general"
    spent_on: date | None = None


class ExpenseUpdate(BaseModel):
    description: RequiredStr | None = Field(default=None, min_length=1, max_length=300)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    category: ExpenseCategory | None = None
    spent_on: date | None = None


class ExpenseRead(ORMModel):
    id: uuid.UUID
    description: str
    amount: Decimal
    currency: str
    category: str
    spent_on: date
    created_at: datetime


def _category(v: str | None) -> str | None:
    return None if v is None else v.strip().lower()


class TransactionCreate(BaseModel):
    kind: Literal["expense", "income"] = "expense"
    description: RequiredStr = Field(min_length=1, max_length=300)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    category: str = Field(default="other", pattern=CATEGORY_PATTERN)
    payment_method: OptionalStr = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=5_000)
    spent_on: date | None = None

    _c = field_validator("category", mode="before")(_category)


class TransactionUpdate(BaseModel):
    kind: Literal["expense", "income"] | None = None
    description: RequiredStr | None = Field(default=None, min_length=1, max_length=300)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    category: str | None = Field(default=None, pattern=CATEGORY_PATTERN)
    payment_method: OptionalStr = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=5_000)
    spent_on: date | None = None

    _c = field_validator("category", mode="before")(_category)


class TransactionRead(ORMModel):
    id: uuid.UUID
    kind: Literal["expense", "income"]
    description: str
    amount: Decimal
    currency: str
    category: str
    payment_method: str | None
    notes: str | None
    spent_on: date
    subscription_id: uuid.UUID | None
    created_at: datetime


class NotificationRead(ORMModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime
