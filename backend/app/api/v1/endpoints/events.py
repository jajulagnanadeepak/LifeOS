import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Query, status

from app.api.crud import check_owned_refs
from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, NotFoundError
from app.models import CalendarEvent, Task
from app.repositories.owned import OwnedRepository
from app.schemas.calendar import CalendarItem, EventCreate, EventRead, EventUpdate
from app.services import calendar_service
from app.utils.time import utcnow

router = APIRouter(prefix="/events", tags=["calendar"])


def _get(db: DbSession, user: CurrentUser, event_id: uuid.UUID) -> CalendarEvent:
    ev = OwnedRepository(db, CalendarEvent, user.id).get(event_id)
    if ev is None:
        raise NotFoundError("Event not found")
    return ev


def _values(data: EventCreate | EventUpdate, exclude_unset: bool) -> dict[str, object]:
    values = data.model_dump(exclude_unset=exclude_unset)
    if values.get("recurrence") is not None and hasattr(data.recurrence, "model_dump"):
        values["recurrence"] = data.recurrence.model_dump(mode="json") if data.recurrence else None
    return values


@router.get("", response_model=list[CalendarItem])
def calendar_range(
    db: DbSession,
    user: CurrentUser,
    start: datetime = Query(description="Range start (ISO date-time with offset)"),
    end: datetime = Query(description="Range end (exclusive)"),
    include_tasks: bool = True,
) -> list[CalendarItem]:
    if start.tzinfo is None or end.tzinfo is None:
        raise AppError("start and end must include a timezone offset")
    if end <= start or (end - start).days > calendar_service.MAX_RANGE_DAYS:
        raise AppError(f"Range must be positive and at most {calendar_service.MAX_RANGE_DAYS} days")
    tz = user.preferences.timezone
    items = [calendar_service.to_item(o) for o in calendar_service.events_in_range(db, user.id, start, end, tz)]
    if include_tasks:
        items.extend(calendar_service.task_items(db, user.id, start, end, tz))
    return items


@router.get("/upcoming", response_model=list[CalendarItem])
def upcoming(
    db: DbSession, user: CurrentUser, days: int = Query(default=14, ge=1, le=90), limit: int = Query(default=10, le=50)
) -> list[CalendarItem]:
    now = utcnow()
    occ = calendar_service.events_in_range(db, user.id, now, now + timedelta(days=days), user.preferences.timezone)
    return [calendar_service.to_item(o) for o in occ[:limit]]


@router.post("", response_model=EventRead, status_code=status.HTTP_201_CREATED)
def create_event(data: EventCreate, db: DbSession, user: CurrentUser) -> EventRead:
    values = _values(data, exclude_unset=False)
    check_owned_refs(db, user, values, {"task_id": Task})
    values["timezone"] = values.get("timezone") or user.preferences.timezone
    if not data.all_day:
        values["start_date"] = values["end_date"] = None
    else:
        values["start_at"] = values["end_at"] = None
    return EventRead.model_validate(OwnedRepository(db, CalendarEvent, user.id).create(**values))


@router.get("/{event_id}", response_model=EventRead)
def get_event(event_id: uuid.UUID, db: DbSession, user: CurrentUser) -> EventRead:
    return EventRead.model_validate(_get(db, user, event_id))


@router.patch("/{event_id}", response_model=EventRead)
def update_event(event_id: uuid.UUID, data: EventUpdate, db: DbSession, user: CurrentUser) -> EventRead:
    ev = _get(db, user, event_id)
    values = _values(data, exclude_unset=True)
    check_owned_refs(db, user, values, {"task_id": Task})
    if "recurrence" in values and data.recurrence is None:
        values["recurrence"] = None
    for k, v in values.items():
        setattr(ev, k, v)
    if ev.all_day:
        ev.start_at = ev.end_at = None
        if ev.start_date and not ev.end_date:
            ev.end_date = ev.start_date
    else:
        ev.start_date = ev.end_date = None
    if ev.all_day and not ev.start_date or (not ev.all_day and not (ev.start_at and ev.end_at)):
        db.rollback()
        raise AppError("Event times are incomplete for the chosen event type")
    db.commit()
    db.refresh(ev)
    return EventRead.model_validate(ev)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    occurrence: date | None = Query(default=None, description="Delete only this occurrence of a repeating event"),
) -> None:
    ev = _get(db, user, event_id)
    if occurrence and ev.recurrence:
        ev.excluded_dates = sorted({*(ev.excluded_dates or []), occurrence.isoformat()})
        db.commit()
        return
    OwnedRepository(db, CalendarEvent, user.id).delete(ev)
