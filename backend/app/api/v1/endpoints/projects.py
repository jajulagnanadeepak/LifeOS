import uuid
from typing import Literal

from fastapi import APIRouter, Query, status
from sqlalchemy import case, func, select

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Project, Task
from app.repositories.owned import OwnedRepository
from app.schemas.records import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


def _with_counts(db: DbSession, projects: list[Project]) -> list[ProjectRead]:
    if not projects:
        return []
    ids = [p.id for p in projects]
    rows = db.execute(
        select(
            Task.project_id,
            func.count().filter(Task.status != "archived"),
            func.sum(case((Task.status == "completed", 1), else_=0)),
        )
        .where(Task.project_id.in_(ids))
        .group_by(Task.project_id)
    ).all()
    counts = {pid: (int(total or 0), int(done or 0)) for pid, total, done in rows}
    out = []
    for p in projects:
        total, done = counts.get(p.id, (0, 0))
        out.append(ProjectRead.model_validate(p).model_copy(update={"task_count": total, "completed_count": done}))
    return out


def _get(db: DbSession, user: CurrentUser, project_id: uuid.UUID) -> Project:
    p = OwnedRepository(db, Project, user.id).get(project_id)
    if p is None:
        raise NotFoundError("Project not found")
    return p


@router.get("", response_model=list[ProjectRead])
def list_projects(
    db: DbSession,
    user: CurrentUser,
    status_: Literal["active", "on_hold", "completed", "archived", "open", "all"] = Query(
        default="open", alias="status"
    ),
) -> list[ProjectRead]:
    stmt = select(Project).where(Project.user_id == user.id)
    if status_ == "open":
        stmt = stmt.where(Project.status.in_(("active", "on_hold")))
    elif status_ != "all":
        stmt = stmt.where(Project.status == status_)
    rows = db.scalars(stmt.order_by(Project.deadline.asc().nulls_last(), Project.created_at.desc()).limit(200)).all()
    return _with_counts(db, list(rows))


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(data: ProjectCreate, db: DbSession, user: CurrentUser) -> ProjectRead:
    p = OwnedRepository(db, Project, user.id).create(**data.model_dump())
    return _with_counts(db, [p])[0]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ProjectRead:
    return _with_counts(db, [_get(db, user, project_id)])[0]


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(project_id: uuid.UUID, data: ProjectUpdate, db: DbSession, user: CurrentUser) -> ProjectRead:
    p = OwnedRepository(db, Project, user.id).update(_get(db, user, project_id), data.model_dump(exclude_unset=True))
    return _with_counts(db, [p])[0]


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    """Deletes the project; its tasks are kept and simply lose the project link."""
    OwnedRepository(db, Project, user.id).delete(_get(db, user, project_id))
