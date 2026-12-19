import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import ColumnElement

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Reminder
from app.repositories.owned import OwnedRepository
from app.schemas.common import Page
from app.schemas.records import ReminderCreate, ReminderRead, ReminderUpdate
from app.utils.pagination import PageParams, page_params
from app.utils.time import utcnow

router = APIRouter(prefix="/reminders", tags=["reminders"])


def _repo(db: DbSession, user: CurrentUser) -> OwnedRepository[Reminder]:
    return OwnedRepository(db, Reminder, user.id)


Repo = Annotated[OwnedRepository[Reminder], Depends(_repo)]


def _get(repo: OwnedRepository[Reminder], rid: uuid.UUID) -> Reminder:
    r = repo.get(rid)
    if r is None:
        raise NotFoundError("Reminder not found")
    return r


@router.get("", response_model=Page[ReminderRead])
def list_reminders(
    repo: Repo,
    page: Annotated[PageParams, Depends(page_params)],
    view: Literal["upcoming", "past", "all"] = Query(default="upcoming"),
) -> Page[ReminderRead]:
    filters: list[ColumnElement[bool]] = []
    order = [Reminder.remind_at.asc()]
    if view == "upcoming":
        filters = [Reminder.is_done.is_(False), Reminder.remind_at >= utcnow()]
    elif view == "past":
        filters = [Reminder.remind_at < utcnow()]
        order = [Reminder.remind_at.desc()]
    items, total = repo.list(filters=filters, order_by=order, limit=page.limit, offset=page.offset)
    return Page(
        items=[ReminderRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )


@router.post("", response_model=ReminderRead, status_code=status.HTTP_201_CREATED)
def create_reminder(data: ReminderCreate, repo: Repo) -> ReminderRead:
    return ReminderRead.model_validate(repo.create(**data.model_dump()))


@router.patch("/{reminder_id}", response_model=ReminderRead)
def update_reminder(reminder_id: uuid.UUID, data: ReminderUpdate, repo: Repo) -> ReminderRead:
    r = _get(repo, reminder_id)
    values = data.model_dump(exclude_unset=True)
    if "remind_at" in values:
        values["notified_at"] = None  # rescheduled: notify again
    return ReminderRead.model_validate(repo.update(r, values))


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(reminder_id: uuid.UUID, repo: Repo) -> None:
    repo.delete(_get(repo, reminder_id))
