from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select

from app.api.crud import check_owned_refs
from app.api.deps import CurrentUser, DbSession
from app.models import FocusSession, Task
from app.repositories.owned import OwnedRepository
from app.schemas.common import Page
from app.schemas.records import FocusSessionCreate, FocusSessionRead, FocusStats
from app.services import task_service
from app.utils.pagination import PageParams, page_params
from app.utils.time import local_day_bounds, local_today, user_zone

router = APIRouter(prefix="/focus", tags=["focus"])


@router.post("/sessions", response_model=FocusSessionRead, status_code=status.HTTP_201_CREATED)
def record_session(data: FocusSessionCreate, db: DbSession, user: CurrentUser) -> FocusSessionRead:
    values = data.model_dump(exclude={"complete_task"})
    check_owned_refs(db, user, values, {"task_id": Task})
    values["duration_seconds"] = int((data.ended_at - data.started_at).total_seconds())
    session = OwnedRepository(db, FocusSession, user.id).create(**values)
    if data.complete_task and data.task_id:
        task = OwnedRepository(db, Task, user.id).get(data.task_id)
        if task and task.status != "completed":
            vals = task_service.normalize_values({"status": "completed"}, task)
            for k, v in vals.items():
                setattr(task, k, v)
            db.flush()
            task_service.spawn_next(db, task)
            db.commit()
    return FocusSessionRead.model_validate(session)


@router.get("/sessions", response_model=Page[FocusSessionRead])
def list_sessions(
    db: DbSession, user: CurrentUser, page: Annotated[PageParams, Depends(page_params)]
) -> Page[FocusSessionRead]:
    items, total = OwnedRepository(db, FocusSession, user.id).list(
        order_by=[FocusSession.started_at.desc()], limit=page.limit, offset=page.offset
    )
    return Page(
        items=[FocusSessionRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )


@router.get("/stats", response_model=FocusStats)
def stats(db: DbSession, user: CurrentUser) -> FocusStats:
    tz = user.preferences.timezone
    today = local_today(tz)
    day_start, day_end = local_day_bounds(today, tz)
    week_start, _ = local_day_bounds(today - timedelta(days=today.weekday()), tz)
    base = (FocusSession.user_id == user.id, FocusSession.kind == "focus")

    def agg(start: object) -> tuple[int, int]:
        row = db.execute(
            select(func.coalesce(func.sum(FocusSession.duration_seconds), 0), func.count()).where(
                *base, FocusSession.started_at >= start, FocusSession.started_at < day_end
            )
        ).one()
        return int(row[0]) // 60, int(row[1])

    today_min, today_n = agg(day_start)
    week_min, week_n = agg(week_start)
    # Streak: consecutive local days (ending today or yesterday) with at least one focus session.
    since, _ = local_day_bounds(today - timedelta(days=60), tz)
    starts = db.scalars(select(FocusSession.started_at).where(*base, FocusSession.started_at >= since)).all()
    zone = user_zone(tz)
    days = {s.astimezone(zone).date() for s in starts}
    streak, cursor = 0, today if today in days else today - timedelta(days=1)
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return FocusStats(
        today_minutes=today_min, week_minutes=week_min, today_sessions=today_n, week_sessions=week_n, streak_days=streak
    )
