import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

SearchType = Literal[
    "task",
    "project",
    "note",
    "idea",
    "document",
    "event",
    "bookmark",
    "reminder",
    "expense",
    "skill",
    "goal",
    "practice",
    "application",
    "question",
]


class SearchHit(BaseModel):
    id: uuid.UUID
    type: SearchType
    title: str
    snippet: str | None
    url: str
    updated_at: datetime
    score: float | None = None
    semantic: bool = False


class SearchGroup(BaseModel):
    type: SearchType
    label: str
    items: list[SearchHit]


class SearchResponse(BaseModel):
    query: str
    total: int
    groups: list[SearchGroup]
    semantic_used: bool = False
