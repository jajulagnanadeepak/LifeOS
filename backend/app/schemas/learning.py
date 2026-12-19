import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import HttpUrl, OptionalStr, ORMModel, RequiredStr


def _aware(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is None:
        raise ValueError("Date-times must include a timezone offset")
    return v


class Resource(BaseModel):
    title: RequiredStr = Field(max_length=200)
    url: HttpUrl = Field(default=None, max_length=2000)


# ---- skills
class SkillCreate(BaseModel):
    name: RequiredStr = Field(max_length=120)
    category: OptionalStr = Field(default=None, max_length=60)
    current_level: int = Field(default=0, ge=0, le=10)
    target_level: int = Field(default=5, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=20_000)
    resources: list[Resource] = Field(default_factory=list, max_length=50)


class SkillUpdate(BaseModel):
    name: RequiredStr | None = Field(default=None, max_length=120)
    category: OptionalStr = Field(default=None, max_length=60)
    current_level: int | None = Field(default=None, ge=0, le=10)
    target_level: int | None = Field(default=None, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=20_000)
    resources: list[Resource] | None = Field(default=None, max_length=50)


class SkillRead(ORMModel):
    id: uuid.UUID
    name: str
    category: str | None
    current_level: int
    target_level: int
    notes: str | None
    resources: list[Resource]
    created_at: datetime
    updated_at: datetime


# ---- goals
GoalStatus = Literal["active", "paused", "completed"]


class GoalCreate(BaseModel):
    title: RequiredStr = Field(max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    skill_id: uuid.UUID | None = None
    target_date: date | None = None
    status: GoalStatus = "active"
    progress: int = Field(default=0, ge=0, le=100)


class GoalUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    skill_id: uuid.UUID | None = None
    target_date: date | None = None
    status: GoalStatus | None = None
    progress: int | None = Field(default=None, ge=0, le=100)


class GoalRead(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    skill_id: uuid.UUID | None
    target_date: date | None
    status: GoalStatus
    progress: int
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---- plans
PlanStatus = Literal["active", "completed", "archived"]


class PlanCreate(BaseModel):
    title: RequiredStr = Field(max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    goal_id: uuid.UUID | None = None
    skill_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: PlanStatus = "active"


class PlanUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    goal_id: uuid.UUID | None = None
    skill_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: PlanStatus | None = None


class PlanRead(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    goal_id: uuid.UUID | None
    skill_id: uuid.UUID | None
    start_date: date | None
    end_date: date | None
    status: PlanStatus
    created_at: datetime
    updated_at: datetime
    session_count: int = 0
    completed_sessions: int = 0


# ---- sessions
class SessionCreate(BaseModel):
    title: RequiredStr = Field(max_length=200)
    plan_id: uuid.UUID | None = None
    skill_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    scheduled_at: datetime | None = None
    duration_minutes: int = Field(default=30, ge=1, le=600)
    notes: str | None = Field(default=None, max_length=10_000)
    completed: bool = False
    actual_minutes: int | None = Field(default=None, ge=0, le=1440)

    _a = field_validator("scheduled_at")(_aware)


class SessionUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=200)
    plan_id: uuid.UUID | None = None
    skill_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    scheduled_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=600)
    actual_minutes: int | None = Field(default=None, ge=0, le=1440)
    notes: str | None = Field(default=None, max_length=10_000)
    completed: bool | None = None

    _a = field_validator("scheduled_at")(_aware)


class SessionComplete(BaseModel):
    actual_minutes: int | None = Field(default=None, ge=0, le=1440)
    notes: str | None = Field(default=None, max_length=10_000)
    schedule_revisions: bool = False


class SessionRead(ORMModel):
    id: uuid.UUID
    title: str
    plan_id: uuid.UUID | None
    skill_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    scheduled_at: datetime | None
    duration_minutes: int
    actual_minutes: int | None
    completed_at: datetime | None
    notes: str | None
    is_revision: bool
    revision_of_id: uuid.UUID | None
    created_at: datetime


class PlanWithSessions(PlanCreate):
    sessions: list[SessionCreate] = Field(default_factory=list, max_length=100)


# ---- practice
class PracticeCreate(BaseModel):
    title: RequiredStr = Field(max_length=300)
    topic: OptionalStr = Field(default=None, max_length=100)
    skill_id: uuid.UUID | None = None
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    status: Literal["todo", "attempted", "solved", "review"] = "solved"
    time_spent_minutes: int | None = Field(default=None, ge=0, le=1440)
    url: HttpUrl = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=10_000)
    mistakes: str | None = Field(default=None, max_length=10_000)
    practiced_on: date | None = None


class PracticeUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=300)
    topic: OptionalStr = Field(default=None, max_length=100)
    skill_id: uuid.UUID | None = None
    difficulty: Literal["easy", "medium", "hard"] | None = None
    status: Literal["todo", "attempted", "solved", "review"] | None = None
    time_spent_minutes: int | None = Field(default=None, ge=0, le=1440)
    url: HttpUrl = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=10_000)
    mistakes: str | None = Field(default=None, max_length=10_000)
    practiced_on: date | None = None


class PracticeRead(ORMModel):
    id: uuid.UUID
    title: str
    topic: str | None
    skill_id: uuid.UUID | None
    difficulty: str
    status: str
    time_spent_minutes: int | None
    url: str | None
    notes: str | None
    mistakes: str | None
    practiced_on: date
    created_at: datetime


class LearningOverview(BaseModel):
    skills: list[SkillRead]
    active_goals: list[GoalRead]
    week_sessions: int
    week_minutes: int
    week_practice: int
    streak_days: int
    upcoming_sessions: list[SessionRead]
    revisions_due: list[SessionRead]
    recent_history: list[dict[str, object]]


# ---- career
class ResumeCreate(BaseModel):
    title: RequiredStr = Field(max_length=200)
    version: str = Field(default="v1", max_length=40)
    target_role: OptionalStr = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=10_000)
    document_id: uuid.UUID | None = None
    is_primary: bool = False


class ResumeUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=200)
    version: str | None = Field(default=None, max_length=40)
    target_role: OptionalStr = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=10_000)
    document_id: uuid.UUID | None = None
    is_primary: bool | None = None


class ResumeRead(ORMModel):
    id: uuid.UUID
    title: str
    version: str
    target_role: str | None
    notes: str | None
    document_id: uuid.UUID | None
    is_primary: bool
    created_at: datetime
    updated_at: datetime


AppStatus = Literal["wishlist", "applied", "screening", "interviewing", "offer", "accepted", "rejected", "withdrawn"]


class ApplicationCreate(BaseModel):
    company: RequiredStr = Field(max_length=200)
    role: RequiredStr = Field(max_length=200)
    location: OptionalStr = Field(default=None, max_length=200)
    job_url: HttpUrl = Field(default=None, max_length=2000)
    source: OptionalStr = Field(default=None, max_length=100)
    status: AppStatus = "applied"
    applied_on: date | None = None
    follow_up_on: date | None = None
    salary: OptionalStr = Field(default=None, max_length=100)
    resume_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=20_000)


class ApplicationUpdate(BaseModel):
    company: RequiredStr | None = Field(default=None, max_length=200)
    role: RequiredStr | None = Field(default=None, max_length=200)
    location: OptionalStr = Field(default=None, max_length=200)
    job_url: HttpUrl = Field(default=None, max_length=2000)
    source: OptionalStr = Field(default=None, max_length=100)
    status: AppStatus | None = None
    applied_on: date | None = None
    follow_up_on: date | None = None
    salary: OptionalStr = Field(default=None, max_length=100)
    resume_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=20_000)


class ApplicationRead(ORMModel):
    id: uuid.UUID
    company: str
    role: str
    location: str | None
    job_url: str | None
    source: str | None
    status: AppStatus
    applied_on: date | None
    follow_up_on: date | None
    salary: str | None
    resume_id: uuid.UUID | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class InterviewCreate(BaseModel):
    application_id: uuid.UUID
    scheduled_at: datetime
    round: str = Field(default="Interview", max_length=100)
    location: OptionalStr = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=10_000)
    outcome: Literal["pending", "passed", "failed", "cancelled"] = "pending"

    _a = field_validator("scheduled_at")(_aware)


class InterviewUpdate(BaseModel):
    scheduled_at: datetime | None = None
    round: str | None = Field(default=None, max_length=100)
    location: OptionalStr = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=10_000)
    outcome: Literal["pending", "passed", "failed", "cancelled"] | None = None

    _a = field_validator("scheduled_at")(_aware)


class InterviewRead(ORMModel):
    id: uuid.UUID
    application_id: uuid.UUID
    scheduled_at: datetime
    round: str
    location: str | None
    notes: str | None
    outcome: str
    created_at: datetime


class QuestionCreate(BaseModel):
    question: RequiredStr = Field(max_length=5_000)
    topic: OptionalStr = Field(default=None, max_length=100)
    answer: str | None = Field(default=None, max_length=20_000)
    difficulty: Literal["easy", "medium", "hard"] | None = None
    confidence: int = Field(default=0, ge=0, le=5)


class QuestionUpdate(BaseModel):
    question: RequiredStr | None = Field(default=None, max_length=5_000)
    topic: OptionalStr = Field(default=None, max_length=100)
    answer: str | None = Field(default=None, max_length=20_000)
    difficulty: Literal["easy", "medium", "hard"] | None = None
    confidence: int | None = Field(default=None, ge=0, le=5)


class QuestionRead(ORMModel):
    id: uuid.UUID
    question: str
    topic: str | None
    answer: str | None
    difficulty: str | None
    confidence: int
    times_practiced: int
    last_practiced_at: datetime | None
    created_at: datetime


class QuestionPractice(BaseModel):
    confidence: int = Field(ge=0, le=5)
    notes: str | None = Field(default=None, max_length=5_000)
