"""A small factory for owner-scoped CRUD routers.

Every generated route filters by the authenticated user. Foreign keys listed in
`owned_refs` are verified to belong to the same user before saving, so a request can
never attach a record to someone else's project, skill or document.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, NotFoundError
from app.models import User
from app.repositories.owned import OwnedRepository
from app.schemas.common import Page
from app.utils.text import escape_like

Hook = Callable[[Session, User, dict[str, Any], Any | None], dict[str, Any]]
AfterHook = Callable[[Session, User, Any], None]
FilterFn = Callable[[str, User], ColumnElement[bool] | None]


@dataclass
class CrudSpec:
    model: Any
    read: type[BaseModel]
    create: type[BaseModel]
    update: type[BaseModel]
    prefix: str
    label: str
    tag: str
    search_fields: Sequence[str] = ()
    default_order: Callable[[], list[Any]] = field(default_factory=lambda: lambda: [])
    sort_options: dict[str, Callable[[], list[Any]]] = field(default_factory=dict)
    filters: dict[str, FilterFn] = field(default_factory=dict)
    owned_refs: dict[str, Any] = field(default_factory=dict)  # field name -> model
    before_save: Hook | None = None
    after_save: AfterHook | None = None
    before_delete: AfterHook | None = None
    max_limit: int = 200


def check_owned_refs(db: Session, user: User, values: dict[str, Any], refs: dict[str, Any]) -> None:
    for name, model in refs.items():
        ref_id = values.get(name)
        if ref_id is None:
            continue
        if OwnedRepository(db, model, user.id).get(ref_id) is None:
            raise AppError(
                f"Referenced {name.removesuffix('_id').replace('_', ' ')} was not found", details={"field": name}
            )


def build_crud_router(spec: CrudSpec) -> APIRouter:
    router = APIRouter(prefix=spec.prefix, tags=[spec.tag])
    Read = spec.read
    Create = spec.create
    Update = spec.update

    def repo(db: Session, user: User) -> OwnedRepository[Any]:
        return OwnedRepository(db, spec.model, user.id)

    def get_or_404(db: Session, user: User, record_id: uuid.UUID) -> Any:
        obj = repo(db, user).get(record_id)
        if obj is None:
            raise NotFoundError(f"{spec.label} not found")
        return obj

    @router.get("", response_model=Page[Read], summary=f"List {spec.label.lower()}s")  # type: ignore[valid-type]
    def list_records(
        request: Request,
        db: DbSession,
        user: CurrentUser,
        q: str | None = Query(default=None, max_length=200),
        sort: str | None = Query(default=None, max_length=30),
        limit: int = Query(default=50, ge=1, le=spec.max_limit),
        offset: int = Query(default=0, ge=0),
    ) -> Page[Any]:
        filters: list[ColumnElement[bool]] = []
        if q and q.strip() and spec.search_fields:
            pattern = f"%{escape_like(q.strip())}%"
            filters.append(or_(*[getattr(spec.model, f).ilike(pattern, escape="\\") for f in spec.search_fields]))
        for key, fn in spec.filters.items():
            raw = request.query_params.get(key)
            if raw not in (None, ""):
                clause = fn(raw, user)
                if clause is not None:
                    filters.append(clause)
        order = spec.sort_options.get(sort or "", spec.default_order)()
        items, total = repo(db, user).list(filters=filters, order_by=order, limit=limit, offset=offset)
        return Page(items=[Read.model_validate(i) for i in items], total=total, limit=limit, offset=offset)

    @router.get("/{record_id}", response_model=Read, summary=f"Get a {spec.label.lower()}")
    def get_record(record_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Any:
        return Read.model_validate(get_or_404(db, user, record_id))

    @router.post("", response_model=Read, status_code=status.HTTP_201_CREATED, summary=f"Create a {spec.label.lower()}")
    def create_record(data: Create, db: DbSession, user: CurrentUser) -> Any:  # type: ignore[valid-type]
        values = data.model_dump()  # type: ignore[attr-defined]
        check_owned_refs(db, user, values, spec.owned_refs)
        if spec.before_save:
            values = spec.before_save(db, user, values, None)
        obj = repo(db, user).create(**values)
        if spec.after_save:
            spec.after_save(db, user, obj)
        return Read.model_validate(obj)

    @router.patch("/{record_id}", response_model=Read, summary=f"Update a {spec.label.lower()}")
    def update_record(record_id: uuid.UUID, data: Update, db: DbSession, user: CurrentUser) -> Any:  # type: ignore[valid-type]
        obj = get_or_404(db, user, record_id)
        values = data.model_dump(exclude_unset=True)  # type: ignore[attr-defined]
        check_owned_refs(db, user, values, spec.owned_refs)
        if spec.before_save:
            values = spec.before_save(db, user, values, obj)
        obj = repo(db, user).update(obj, values)
        if spec.after_save:
            spec.after_save(db, user, obj)
        return Read.model_validate(obj)

    @router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT, summary=f"Delete a {spec.label.lower()}")
    def delete_record(record_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
        obj = get_or_404(db, user, record_id)
        if spec.before_delete:
            spec.before_delete(db, user, obj)
        repo(db, user).delete(obj)

    return router


def eq_filter(column: Any, cast: Callable[[str], Any] = str) -> FilterFn:
    def fn(raw: str, _: User) -> ColumnElement[bool] | None:
        try:
            clause: ColumnElement[bool] = column == cast(raw)
            return clause
        except ValueError:
            return None

    return fn


def bool_filter(column: Any) -> FilterFn:
    return lambda raw, _: column.is_(raw.lower() in ("1", "true", "yes"))


def tag_filter(column: Any) -> FilterFn:
    """Matches rows whose JSON tag list contains the tag."""
    from sqlalchemy import cast, literal
    from sqlalchemy.dialects.postgresql import JSONB

    return lambda raw, _: cast(column, JSONB).contains(cast(literal(f'["{raw.strip().lower()}"]'), JSONB))


def ids_owned(db: Session, model: Any, user_id: uuid.UUID, ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    rows = db.scalars(select(model.id).where(model.user_id == user_id, model.id.in_(ids))).all()
    return set(rows)
