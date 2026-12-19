import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ORMModel, RequiredStr

TriggerType = Literal["schedule", "task_due", "subscription_due", "manual"]
ActionType = Literal["create_notification", "create_task", "create_reminder", "generate_summary"]


class ScheduleConfig(BaseModel):
    freq: Literal["daily", "weekly", "monthly"] = "daily"
    time: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    day_of_month: int = Field(default=1, ge=1, le=31)

    @field_validator("weekdays")
    @classmethod
    def days(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("Weekdays use 0 (Monday) to 6 (Sunday)")
        return sorted(set(v))


class DueConfig(BaseModel):
    days_before: int = Field(default=1, ge=0, le=30)
    high_priority_only: bool = False


class NotificationAction(BaseModel):
    title: RequiredStr = Field(max_length=200)
    body: str | None = Field(default=None, max_length=2_000)


class TaskAction(BaseModel):
    title: RequiredStr = Field(max_length=300)
    priority: Literal["low", "medium", "high"] = "medium"
    due_in_days: int | None = Field(default=0, ge=0, le=365)


class ReminderAction(BaseModel):
    title: RequiredStr = Field(max_length=300)
    remind_in_minutes: int = Field(default=60, ge=0, le=60 * 24 * 30)


class SummaryAction(BaseModel):
    kind: Literal["daily_briefing", "weekly_review", "learning_summary"] = "daily_briefing"


TRIGGER_MODELS: dict[str, type[BaseModel] | None] = {
    "schedule": ScheduleConfig,
    "task_due": DueConfig,
    "subscription_due": DueConfig,
    "manual": None,
}
ACTION_MODELS: dict[str, type[BaseModel]] = {
    "create_notification": NotificationAction,
    "create_task": TaskAction,
    "create_reminder": ReminderAction,
    "generate_summary": SummaryAction,
}


def _validate_configs(
    trigger: str, tcfg: dict[str, Any], action: str, acfg: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    tm = TRIGGER_MODELS[trigger]
    tcfg = tm.model_validate(tcfg).model_dump() if tm else {}
    acfg = ACTION_MODELS[action].model_validate(acfg).model_dump()
    if trigger in ("task_due", "subscription_due") and action not in ("create_notification", "create_task"):
        raise ValueError("Due-date triggers support the 'create notification' and 'create task' actions")
    return tcfg, acfg


class AutomationCreate(BaseModel):
    name: RequiredStr = Field(max_length=200)
    description: str | None = Field(default=None, max_length=2_000)
    trigger_type: TriggerType
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    action_type: ActionType
    action_config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="after")
    def configs(self) -> "AutomationCreate":
        self.trigger_config, self.action_config = _validate_configs(
            self.trigger_type, self.trigger_config, self.action_type, self.action_config
        )
        return self


class AutomationUpdate(BaseModel):
    name: RequiredStr | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2_000)
    trigger_type: TriggerType | None = None
    trigger_config: dict[str, Any] | None = None
    action_type: ActionType | None = None
    action_config: dict[str, Any] | None = None
    enabled: bool | None = None


class AutomationRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    trigger_type: TriggerType
    trigger_config: dict[str, Any]
    action_type: ActionType
    action_config: dict[str, Any]
    enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    run_count: int
    created_at: datetime
    updated_at: datetime


class AutomationRunRead(ORMModel):
    id: uuid.UUID
    automation_id: uuid.UUID
    run_key: str
    status: str
    message: str | None
    created_at: datetime
    finished_at: datetime | None


AUTOMATION_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "description": {"type": "string"},
        "trigger_type": {"type": "string", "enum": ["schedule", "task_due", "subscription_due", "manual"]},
        "trigger_config": {
            "type": "object",
            "properties": {
                "freq": {"type": "string", "enum": ["daily", "weekly", "monthly"]},
                "time": {"type": "string"},
                "weekdays": {"type": "array", "items": {"type": "integer"}},
                "day_of_month": {"type": "integer"},
                "days_before": {"type": "integer"},
                "high_priority_only": {"type": "boolean"},
            },
        },
        "action_type": {
            "type": "string",
            "enum": ["create_notification", "create_task", "create_reminder", "generate_summary"],
        },
        "action_config": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                "due_in_days": {"type": "integer"},
                "remind_in_minutes": {"type": "integer"},
                "kind": {"type": "string", "enum": ["daily_briefing", "weekly_review", "learning_summary"]},
            },
        },
    },
    "required": ["name", "trigger_type", "trigger_config", "action_type", "action_config"],
}
