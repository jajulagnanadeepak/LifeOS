from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class Message(BaseModel):
    message: str


def strip_required(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Must not be blank")
    return v


def strip_optional(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


def normalize_tags(v: list[str] | None) -> list[str]:
    """Lower-cased, trimmed, de-duplicated tags (max 20, 40 chars each)."""
    seen: list[str] = []
    for raw in v or []:
        t = raw.strip().lower()[:40]
        if t and t not in seen:
            seen.append(t)
    return seen[:20]


Tags = Annotated[list[str], AfterValidator(normalize_tags)]
RequiredStr = Annotated[str, AfterValidator(strip_required)]
OptionalStr = Annotated[str | None, AfterValidator(strip_optional)]


def http_url(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.strip()
    if not v.lower().startswith(("http://", "https://")):
        raise ValueError("Use a full web address starting with http:// or https://")
    return v


HttpUrl = Annotated[str | None, AfterValidator(http_url)]


class RecurrenceRule(BaseModel):
    freq: Literal["daily", "weekly", "monthly", "yearly"]
    interval: int = Field(default=1, ge=1, le=365)
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    until: date | None = None

    @field_validator("weekdays")
    @classmethod
    def valid_days(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("Weekdays use 0 (Monday) to 6 (Sunday)")
        return sorted(set(v))
