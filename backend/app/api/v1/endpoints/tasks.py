import uuid
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import ColumnElement, case, func, nulls_last, or_, select

from app.api.crud import check_owned_refs, tag_filter
from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Project, Task
from app.repositories.owned import OwnedRepository
from app.schemas.common import Page
from app.schemas.records import TaskCreate, TaskOverview, TaskRead, TaskUpdate
from app.services import task_service
from app.utils.pagination import PageParams, page_params
from app.utils.text import escape_like
from app.utils.time import local_day_bounds, local_today

router = APIRouter(prefix="/tasks", tags=["tasks"])

TaskView = Literal["all", "open", "today", "my_day", "overdue", "upcoming", "important", "completed", "archived"]
OPEN = ("not_started", "in_progress")


def _repo(db: DbSession, user: CurrentUser) -> OwnedRepository[Task]:
    return OwnedRepository(db, Task, user.id)


Repo = Annotated[OwnedRepository[Task], Depends(_repo)]
_PRIORITY_RANK = case({"high": 0, "medium": 1, "low": 2}, value=Task.priority)


@router.get("", response_model=Page[TaskRead])
def list_tasks(
    repo: Repo,
    user: CurrentUser,
    page: Annotated[PageParams, Depends(page_params)],
    view: TaskView = Query(default="open"),
    q: str | None = Query(default=None, max_length=200),
    priority: Literal["low", "medium", "high"] | None = None,
    status_: Literal["not_started", "in_progress", "completed", "archived"] | None = Query(
        default=None, alias="status"
    ),
    project_id: uuid.UUID | None = None,
    category: str | None = Query(default=None, max_length=60),
    tag: str | None = Query(default=None, max_length=40),
    sort: Literal["due", "priority", "created", "title", "updated"] = "due",
) -> Page[TaskRead]:
    today = local_today(user.preferences.timezone)
    filters: list[ColumnElement[bool]] = []
    open_ = Task.status.in_(OPEN)
    if view in ("open", "today", "my_day", "overdue", "upcoming", "important"):
        filters.append(open_)
    if view == "today":
        filters.append(Task.due_date == today)
    elif view == "my_day":
        filters.append(Task.due_date <= today)
    elif view == "overdue":
        filters.append(Task.due_date < today)
    elif view == "upcoming":
        filters.append(Task.due_date > today)
    elif view == "important":
        filters.append(Task.priority == "high")
    elif view == "completed":
        filters.append(Task.status == "completed")
    elif view == "archived":
        filters.append(Task.status == "archived")
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(or_(Task.title.ilike(pattern, escape="\\"), Task.description.ilike(pattern, escape="\\")))
    if priority:
        filters.append(Task.priority == priority)
    if status_:
        filters.append(Task.status == status_)
    if project_id:
        filters.append(Task.project_id == project_id)
    if category:
        filters.append(Task.category == category)
    if tag:
        clause = tag_filter(Task.tags)(tag, user)
        if clause is not None:
            filters.append(clause)

    order_map: dict[str, list[Any]] = {
        "due": [
            nulls_last(Task.due_date.asc()),
            nulls_last(Task.due_time.asc()),
            _PRIORITY_RANK,
            Task.created_at.desc(),
        ],
        "priority": [_PRIORITY_RANK, nulls_last(Task.due_date.asc()), Task.created_at.desc()],
        "created": [Task.created_at.desc()],
        "updated": [Task.updated_at.desc()],
        "title": [func.lower(Task.title).asc()],
    }
    order = order_map[sort]
    if view == "completed" and sort == "due":
        order = [Task.completed_at.desc()]
    items, total = repo.list(filters=filters, order_by=order, limit=page.limit, offset=page.offset)
    return Page(items=[TaskRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset)


@router.get("/overview", response_model=TaskOverview)
def overview(db: DbSession, user: CurrentUser) -> TaskOverview:
    tz = user.preferences.timezone
    today = local_today(tz)
    start, end = local_day_bounds(today, tz)
    owner = Task.user_id == user.id
    open_ = Task.status.in_(OPEN)

    def count(*where: ColumnElement[bool]) -> int:
        return db.scalar(select(func.count()).select_from(Task).where(owner, *where)) or 0

    week = db.execute(
        select(Task.due_date, func.count())
        .where(owner, open_, Task.due_date > today, Task.due_date <= today + timedelta(days=7))
        .group_by(Task.due_date)
        .order_by(Task.due_date)
    ).all()
    return TaskOverview(
        today=today,
        due_today=count(Task.due_date == today, Task.status != "archived"),
        completed_today=count(Task.completed_at >= start, Task.completed_at < end, Task.status == "completed"),
        overdue=count(open_, Task.due_date < today),
        important=count(open_, Task.priority == "high"),
        upcoming_week=[{"date": d.isoformat(), "count": n} for d, n in week if d is not None],
    )


@router.get("/categories", response_model=list[str])
def categories(db: DbSession, user: CurrentUser) -> list[str]:
    rows = db.scalars(
        select(Task.category).where(Task.user_id == user.id, Task.category.is_not(None)).distinct().limit(100)
    ).all()
    return sorted(r for r in rows if r)


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, db: DbSession, user: CurrentUser) -> TaskRead:
    values = data.model_dump()
    check_owned_refs(db, user, values, {"project_id": Project})
    return TaskRead.model_validate(task_service.create_task(db, user, values))


def _get(repo: OwnedRepository[Task], task_id: uuid.UUID) -> Task:
    task = repo.get(task_id)
    if task is None:
        raise NotFoundError("Task not found")
    return task


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: uuid.UUID, repo: Repo) -> TaskRead:
    return TaskRead.model_validate(_get(repo, task_id))


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: uuid.UUID, data: TaskUpdate, repo: Repo, db: DbSession, user: CurrentUser) -> TaskRead:
    task = _get(repo, task_id)
    values = data.model_dump(exclude_unset=True)
    check_owned_refs(db, user, values, {"project_id": Project})
    was_completed = task.status == "completed"
    values = task_service.normalize_values(values, task)
    for k, v in values.items():
        setattr(task, k, v)
    db.flush()
    if task.status == "completed" and not was_completed:
        task_service.spawn_next(db, task)
    db.commit()
    db.refresh(task)
    return TaskRead.model_validate(task)


@router.post("/{task_id}/duplicate", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def duplicate(task_id: uuid.UUID, repo: Repo, db: DbSession) -> TaskRead:
    return TaskRead.model_validate(task_service.duplicate_task(db, _get(repo, task_id)))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: uuid.UUID, repo: Repo) -> None:
    repo.delete(_get(repo, task_id))
