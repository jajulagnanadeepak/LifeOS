import uuid
from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ORMModel, RequiredStr

Mode = Literal["general", "personal", "documents"]


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    mode: Mode = "general"
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)


class ConversationUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=200)
    mode: Mode | None = None
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)


class ConversationRead(ORMModel):
    id: uuid.UUID
    title: str
    mode: Mode
    document_ids: list[str]
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    content: RequiredStr = Field(max_length=8_000)
    stream: bool = False


class MessageRead(ORMModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    sources: list[dict[str, Any]]
    actions: list[dict[str, Any]]
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime


class ActionDecision(BaseModel):
    decision: Literal["confirm", "dismiss"]
    payload: dict[str, Any] | None = None  # the user's edited version of the proposal


# ---- action payloads (strictly validated before anything is created) ----
def _aware(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is None:
        raise ValueError("Date-times must include a timezone offset")
    return v


class CreateTaskAction(BaseModel):
    title: RequiredStr = Field(max_length=300)
    description: str | None = Field(default=None, max_length=5_000)
    due_date: date | None = None
    due_time: time | None = None
    priority: Literal["low", "medium", "high"] = "medium"
    remind_at: datetime | None = None

    _a = field_validator("remind_at")(_aware)


class CreateNoteAction(BaseModel):
    title: RequiredStr = Field(max_length=300)
    content: str = Field(default="", max_length=50_000)
    tags: list[str] = Field(default_factory=list, max_length=10)


class CreateReminderAction(BaseModel):
    title: RequiredStr = Field(max_length=300)
    remind_at: datetime

    _a = field_validator("remind_at")(_aware)


class CreateEventAction(BaseModel):
    title: RequiredStr = Field(max_length=300)
    all_day: bool = False
    start_at: datetime | None = None
    end_at: datetime | None = None
    start_date: date | None = None
    location: str | None = Field(default=None, max_length=300)

    _a = field_validator("start_at", "end_at")(_aware)

    @model_validator(mode="after")
    def shape(self) -> "CreateEventAction":
        if self.all_day and not self.start_date:
            raise ValueError("All-day events need start_date")
        if not self.all_day and not self.start_at:
            raise ValueError("Timed events need start_at")
        return self


class StudySessionDraft(BaseModel):
    title: RequiredStr = Field(max_length=200)
    scheduled_at: datetime | None = None
    duration_minutes: int = Field(default=45, ge=5, le=480)

    _a = field_validator("scheduled_at")(_aware)


class CreateStudyPlanAction(BaseModel):
    title: RequiredStr = Field(max_length=200)
    description: str | None = Field(default=None, max_length=5_000)
    sessions: list[StudySessionDraft] = Field(default_factory=list, max_length=60)


ACTION_SCHEMAS: dict[str, type[BaseModel]] = {
    "create_task": CreateTaskAction,
    "create_note": CreateNoteAction,
    "create_reminder": CreateReminderAction,
    "create_event": CreateEventAction,
    "create_study_plan": CreateStudyPlanAction,
}


class QuickCaptureRequest(BaseModel):
    text: RequiredStr = Field(max_length=1_000)


class QuickCaptureProposal(BaseModel):
    kind: Literal["task", "reminder", "note", "idea", "expense", "event", "bookmark"]
    fields: dict[str, Any]
    explanation: str | None = None
    model: str | None = None


class DocumentAssistRequest(BaseModel):
    task: Literal["summary", "key_points", "action_items", "explain"]
    focus: str | None = Field(default=None, max_length=2_000)


class AssistResult(BaseModel):
    text: str
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    truncated: bool = False


class StudyPlanRequest(BaseModel):
    goal: RequiredStr = Field(max_length=500)
    weeks: int = Field(default=4, ge=1, le=26)
    hours_per_week: float = Field(default=5, gt=0, le=60)
    start_date: date | None = None


class AutomationDraftRequest(BaseModel):
    text: RequiredStr = Field(max_length=1_000)
