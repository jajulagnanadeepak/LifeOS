"""Reminder, task, deadline and calendar notifications (scheduler jobs).

Each job is idempotent: notifications carry a dedupe key, and per-row markers
(`notified_at`, `reminder_notified_at`) avoid re-scanning handled rows.
"""

import asyncio
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import CalendarEvent, Reminder, Task, User
from app.services import calendar_service
from app.services.notifications import notify
from app.utils.time import local_today, utcnow

log = get_logger(__name__)


def scan_due_reminders(db: Session) -> int:
    """Phase 1 standalone reminders -> notifications."""
    now = utcnow()
    due = db.scalars(
        select(Reminder)
        .where(Reminder.is_done.is_(False), Reminder.notified_at.is_(None), Reminder.remind_at <= now)
        .with_for_update(skip_locked=True)
        .limit(200)
    ).all()
    created = 0
    for r in due:
        if notify(
            db,
            r.user_id,
            "reminder",
            r.title,
            r.notes,
            "/my-day",
            dedupe_key=f"reminder:{r.id}:{r.remind_at.isoformat()}",
        ):
            created += 1
        r.notified_at = now
    db.commit()
    return created


def scan_task_reminders(db: Session) -> int:
    now = utcnow()
    due = db.scalars(
        select(Task)
        .where(Task.remind_at.is_not(None), Task.reminder_notified_at.is_(None), Task.remind_at <= now)
        .with_for_update(skip_locked=True)
        .limit(200)
    ).all()
    created = 0
    for t in due:
        assert t.remind_at
        if t.status in ("not_started", "in_progress"):
            body = f"Due {t.due_date.isoformat()}" if t.due_date else None
            if notify(
                db, t.user_id, "task", t.title, body, f"/my-day?task={t.id}", f"task:{t.id}:{t.remind_at.isoformat()}"
            ):
                created += 1
        t.reminder_notified_at = now
    db.commit()
    return created


def scan_deadlines(db: Session) -> int:
    """Open tasks due tomorrow (in each user's time zone) get one 'due tomorrow' notification."""
    today_utc = utcnow().date()
    rows = db.execute(
        select(Task, User)
        .join(User, User.id == Task.user_id)
        .where(
            Task.status.in_(("not_started", "in_progress")),
            Task.due_date >= today_utc,
            Task.due_date <= today_utc + timedelta(days=2),
        )
        .limit(2000)
    ).all()
    created = 0
    for task, user in rows:
        tomorrow = local_today(user.preferences.timezone) + timedelta(days=1)
        if task.due_date != tomorrow:
            continue
        if notify(
            db,
            user.id,
            "deadline",
            f"Due tomorrow: {task.title}",
            None,
            f"/my-day?task={task.id}",
            f"deadline:{task.id}:{task.due_date.isoformat()}",
        ):
            created += 1
    db.commit()
    return created


def scan_event_reminders(db: Session) -> int:
    """Notifies `reminder_minutes` before each event occurrence (recurring included)."""
    now = utcnow()
    events = db.scalars(select(CalendarEvent).where(CalendarEvent.reminder_minutes.is_not(None)).limit(5000)).all()
    created = 0
    for ev in events:
        assert ev.reminder_minutes is not None
        lead = timedelta(minutes=ev.reminder_minutes)
        window_end = now + lead + timedelta(minutes=1)
        for occ in calendar_service.expand(ev, now - timedelta(minutes=1), window_end, ev.timezone):
            start = calendar_service.occurrence_start_utc(occ)
            if start - lead <= now < start + timedelta(minutes=1):
                when = "now" if ev.reminder_minutes == 0 else f"in {ev.reminder_minutes} min"
                if notify(
                    db,
                    ev.user_id,
                    "event",
                    ev.title,
                    f"Starts {when}" + (f" · {ev.location}" if ev.location else ""),
                    f"/calendar?date={occ.day.isoformat()}",
                    f"event:{ev.id}:{start.isoformat()}",
                ):
                    created += 1
    db.commit()
    return created


async def run_scanner(stop: asyncio.Event) -> None:
    """Phase 1 entry point; the scheduler now runs every job."""
    from app.services.scheduler import run_scheduler

    await run_scheduler(stop)
