import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import ColumnElement, func, or_, select

from app.api.crud import tag_filter
from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, NotFoundError
from app.models import Note, Project
from app.repositories.owned import OwnedRepository
from app.schemas.common import Page
from app.schemas.records import IdeaConvert, NoteCreate, NoteRead, NoteUpdate, ProjectRead, TaskRead
from app.services import knowledge_service, task_service
from app.utils.pagination import PageParams, page_params
from app.utils.text import escape_like

router = APIRouter(prefix="/notes", tags=["notes"])


def _repo(db: DbSession, user: CurrentUser) -> OwnedRepository[Note]:
    return OwnedRepository(db, Note, user.id)


Repo = Annotated[OwnedRepository[Note], Depends(_repo)]


def _get(repo: OwnedRepository[Note], note_id: uuid.UUID) -> Note:
    note = repo.get(note_id)
    if note is None:
        raise NotFoundError("Note not found")
    return note


@router.get("", response_model=Page[NoteRead])
def list_notes(
    repo: Repo,
    user: CurrentUser,
    page: Annotated[PageParams, Depends(page_params)],
    kind: Literal["note", "idea"] | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    folder: str | None = Query(default=None, max_length=100),
    tag: str | None = Query(default=None, max_length=40),
    favorite: bool | None = None,
    archived: bool = False,
    status_: str | None = Query(default=None, alias="status", max_length=12),
    sort: Literal["updated", "created", "title"] = "updated",
) -> Page[NoteRead]:
    filters: list[ColumnElement[bool]] = [Note.is_archived.is_(archived)]
    if kind:
        filters.append(Note.kind == kind)
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(or_(Note.title.ilike(pattern, escape="\\"), Note.content.ilike(pattern, escape="\\")))
    if folder is not None:
        filters.append(Note.folder.is_(None) if folder == "" else Note.folder == folder)
    if tag:
        clause = tag_filter(Note.tags)(tag, user)
        if clause is not None:
            filters.append(clause)
    if favorite is not None:
        filters.append(Note.is_favorite.is_(favorite))
    if status_:
        filters.append(Note.status == status_)
    orders: dict[str, list[Any]] = {
        "updated": [Note.is_pinned.desc(), Note.updated_at.desc()],
        "created": [Note.is_pinned.desc(), Note.created_at.desc()],
        "title": [Note.is_pinned.desc(), func.lower(Note.title)],
    }
    order = orders[sort]
    items, total = repo.list(filters=filters, order_by=order, limit=page.limit, offset=page.offset)
    return Page(items=[NoteRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset)


@router.get("/folders", response_model=list[dict[str, object]])
def folders(db: DbSession, user: CurrentUser) -> list[dict[str, object]]:
    rows = db.execute(
        select(Note.folder, func.count())
        .where(Note.user_id == user.id, Note.is_archived.is_(False), Note.kind == "note")
        .group_by(Note.folder)
        .order_by(Note.folder.nulls_first())
    ).all()
    return [{"name": f, "count": n} for f, n in rows]


@router.get("/tags", response_model=list[str])
def tags(db: DbSession, user: CurrentUser) -> list[str]:
    rows = db.scalars(select(Note.tags).where(Note.user_id == user.id).limit(2000)).all()
    return sorted({t for row in rows for t in (row or [])})


@router.post("", response_model=NoteRead, status_code=status.HTTP_201_CREATED)
def create_note(data: NoteCreate, db: DbSession, repo: Repo) -> NoteRead:
    values = data.model_dump()
    if values["kind"] == "idea" and not values.get("status"):
        values["status"] = "new"
    note = repo.create(**values)
    knowledge_service.index_note(db, note)
    db.commit()
    return NoteRead.model_validate(note)


@router.get("/{note_id}", response_model=NoteRead)
def get_note(note_id: uuid.UUID, repo: Repo) -> NoteRead:
    return NoteRead.model_validate(_get(repo, note_id))


@router.patch("/{note_id}", response_model=NoteRead)
def update_note(note_id: uuid.UUID, data: NoteUpdate, db: DbSession, repo: Repo) -> NoteRead:
    note = _get(repo, note_id)
    values = data.model_dump(exclude_unset=True)
    reindex = "title" in values or "content" in values
    note = repo.update(note, values)
    if reindex:
        knowledge_service.index_note(db, note)
        db.commit()
    return NoteRead.model_validate(note)


@router.post("/{note_id}/convert", response_model=dict[str, object])
def convert_idea(
    note_id: uuid.UUID, data: IdeaConvert, db: DbSession, repo: Repo, user: CurrentUser
) -> dict[str, object]:
    """Turns an idea into a task or a project. The idea is kept and linked to the result."""
    note = _get(repo, note_id)
    if note.kind != "idea":
        raise AppError("Only ideas can be converted")
    if data.to == "task":
        task = task_service.create_task(
            db,
            user,
            {"title": note.title, "description": note.content or None, "priority": note.priority or "medium"},
        )
        note.converted_task_id = task.id
        note.status = "planned"
        db.commit()
        return {"type": "task", "task": TaskRead.model_validate(task).model_dump(mode="json")}
    project = Project(user_id=user.id, name=note.title[:200], description=note.content or None)
    db.add(project)
    db.flush()
    note.converted_project_id = project.id
    note.status = "planned"
    db.commit()
    db.refresh(project)
    return {"type": "project", "project": ProjectRead.model_validate(project).model_dump(mode="json")}


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: uuid.UUID, db: DbSession, repo: Repo) -> None:
    note = _get(repo, note_id)
    knowledge_service.delete_source(db, "note", note.id)
    repo.delete(note)
