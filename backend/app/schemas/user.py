import uuid
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel


def validate_timezone(v: str) -> str:
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Unknown IANA timezone") from None
    return v


class UserRead(ORMModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    avatar_url: str | None
    created_at: datetime
    last_login_at: datetime | None


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=500)


DashboardWidget = Literal["tasks", "reminders", "calendar", "notes", "documents", "learning", "expenses", "activity"]


class PreferencesRead(ORMModel):
    theme: Literal["light", "dark", "system"]
    timezone: str
    date_format: str
    time_format: Literal["12h", "24h"]
    week_starts_on: Literal["monday", "sunday"]
    default_currency: str
    hidden_dashboard_widgets: list[str]


class PreferencesUpdate(BaseModel):
    theme: Literal["light", "dark", "system"] | None = None
    timezone: str | None = None
    date_format: Literal["MMM d, yyyy", "dd/MM/yyyy", "MM/dd/yyyy", "yyyy-MM-dd"] | None = None
    time_format: Literal["12h", "24h"] | None = None
    week_starts_on: Literal["monday", "sunday"] | None = None
    default_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    hidden_dashboard_widgets: list[DashboardWidget] | None = None

    @field_validator("timezone")
    @classmethod
    def tz(cls, v: str | None) -> str | None:
        return None if v is None else validate_timezone(v)


class SettingsRead(ORMModel):
    notify_in_app: bool
    notify_email: bool
    notify_reminders: bool
    notify_weekly_summary: bool
    privacy_store_search_history: bool
    privacy_ai_use_personal_data: bool
    notify_tasks: bool = True
    notify_events: bool = True
    notify_deadlines: bool = True
    notify_subscriptions: bool = True
    notify_budget: bool = True
    notify_study: bool = True
    notify_career: bool = True
    notify_automations: bool = True
    briefing_daily_enabled: bool = False
    briefing_time: str = "08:00"
    weekly_review_enabled: bool = False
    weekly_review_day: int = 6


class SettingsUpdate(BaseModel):
    notify_in_app: bool | None = None
    notify_email: bool | None = None
    notify_reminders: bool | None = None
    notify_weekly_summary: bool | None = None
    privacy_store_search_history: bool | None = None
    privacy_ai_use_personal_data: bool | None = None
    notify_tasks: bool | None = None
    notify_events: bool | None = None
    notify_deadlines: bool | None = None
    notify_subscriptions: bool | None = None
    notify_budget: bool | None = None
    notify_study: bool | None = None
    notify_career: bool | None = None
    notify_automations: bool | None = None
    briefing_daily_enabled: bool | None = None
    briefing_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    weekly_review_enabled: bool | None = None
    weekly_review_day: int | None = Field(default=None, ge=0, le=6)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm: str = Field(pattern=r"^DELETE$")


class SessionRead(ORMModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    user_agent: str | None
    ip_address: str | None
    current: bool = False
