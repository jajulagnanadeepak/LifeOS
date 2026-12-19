import uuid
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.crud import CrudSpec, bool_filter, build_crud_router, eq_filter, tag_filter
from app.api.deps import CurrentUser, DbSession
from app.models import Bookmark, User
from app.schemas.common import HttpUrl, OptionalStr, ORMModel, Tags


class BookmarkCreate(BaseModel):
    url: HttpUrl = Field(max_length=2000)
    title: OptionalStr = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5_000)
    category: OptionalStr = Field(default=None, max_length=60)
    tags: Tags = Field(default_factory=list)
    is_favorite: bool = False


class BookmarkUpdate(BaseModel):
    url: HttpUrl = Field(default=None, max_length=2000)
    title: OptionalStr = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5_000)
    category: OptionalStr = Field(default=None, max_length=60)
    tags: Tags | None = None
    is_favorite: bool | None = None


class BookmarkRead(ORMModel):
    id: uuid.UUID
    url: str
    title: str
    description: str | None
    category: str | None
    tags: list[str]
    is_favorite: bool
    created_at: datetime
    updated_at: datetime


def _defaults(_: Session, __: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if obj is None and values.get("url") is None:
        from app.core.errors import AppError

        raise AppError("A web address is required")
    if "url" in values and values["url"] is None:
        values.pop("url")
    # No server-side fetch of the page (avoids SSRF); the host name is a sensible default title.
    if not values.get("title") and (obj is None or "title" in values):
        url = values.get("url") or (obj.url if obj else "")
        values["title"] = urlparse(url).hostname or url[:300]
    return values


spec = CrudSpec(
    model=Bookmark,
    read=BookmarkRead,
    create=BookmarkCreate,
    update=BookmarkUpdate,
    prefix="/bookmarks",
    label="Bookmark",
    tag="bookmarks",
    search_fields=("title", "description", "url", "category"),
    default_order=lambda: [Bookmark.is_favorite.desc(), Bookmark.created_at.desc()],
    sort_options={"title": lambda: [func.lower(Bookmark.title)], "created": lambda: [Bookmark.created_at.desc()]},
    filters={
        "category": eq_filter(Bookmark.category),
        "favorite": bool_filter(Bookmark.is_favorite),
        "tag": tag_filter(Bookmark.tags),
    },
    before_save=_defaults,
)
crud = build_crud_router(spec)
router = APIRouter()


@router.get("/bookmarks/categories", tags=["bookmarks"], response_model=list[str])
def categories(db: DbSession, user: CurrentUser) -> list[str]:
    rows = db.scalars(
        Bookmark.__table__.select()
        .with_only_columns(Bookmark.category)
        .where(Bookmark.user_id == user.id, Bookmark.category.is_not(None))
        .distinct()
    ).all()
    return sorted(r for r in rows if r)


router.include_router(crud)
