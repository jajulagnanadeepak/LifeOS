"""Trigger -> action automations.

Idempotency: every execution inserts an `automation_runs` row keyed by
(automation_id, run_key) *before* the action runs. The key is the scheduled slot
(e.g. "schedule:2027-01-04T08:00:00+00:00") or the record and date for due-date triggers
("task:<id>:2027-01-05"), so a slot can never run twice, even if the scheduler retries.
Templates use string.Template ($-free {name} placeholders are mapped safely), so a user's
text can never reach attribute access or code execution.
"""

import re
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import Automation, AutomationRun, Reminder, Subscription, Task, User
from app.services import task_service
from app.services.notifications import notify
from app.utils.recurrence import add_months
from app.utils.time import local_today, user_zone, utcnow

log = get_logger(__name__)
_PLACEHOLDER = re.compile(r"\{(task_title|due_date|subscription_name|amount|date|days)\}")


def render(template: str, values: dict[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def next_schedule_run(cfg: dict[str, Any], tz: str, after: datetime) -> datetime:
    """Next run strictly after `after` for a schedule config, in the user's time zone (DST-aware)."""
    zone = user_zone(tz)
    hh, mm = (int(x) for x in str(cfg.get("time", "08:00")).split(":"))
    local_after = after.astimezone(zone)
    day = local_after.date()
    freq = cfg.get("freq", "daily")
    weekdays = set(cfg.get("weekdays") or [])
    dom = int(cfg.get("day_of_month") or 1)
    for _ in range(400):
        candidate = datetime.combine(day, time(hh, mm), tzinfo=zone)
        ok = (
            freq == "daily"
            or (freq == "weekly" and (day.weekday() in weekdays if weekdays else day.weekday() == 0))
            or (freq == "monthly" and day == add_months(date(day.year, day.month, 1), 0, dom))
        )
        if ok and candidate > local_after:
            return candidate.astimezone(after.tzinfo or zone)
        day += timedelta(days=1)
    raise ValueError("Could not compute the next run")


def refresh_next_run(a: Automation, user: User) -> None:
    if a.enabled and a.trigger_type == "schedule":
        a.next_run_at = next_schedule_run(a.trigger_config, user.preferences.timezone, utcnow())
    else:
        a.next_run_at = None


def _claim(db: Session, a: Automation, run_key: str) -> uuid.UUID | None:
    stmt = (
        insert(AutomationRun)
        .values(id=uuid.uuid4(), automation_id=a.id, user_id=a.user_id, run_key=run_key[:200], status="running")
        .on_conflict_do_nothing(index_elements=["automation_id", "run_key"])
        .returning(AutomationRun.id)
    )
    return db.scalar(stmt)


def summary_text(db: Session, user: User, kind: str) -> tuple[str, str, str]:
    from app.services import briefing_service, learning_service

    if kind == "weekly_review":
        r = briefing_service.weekly_review(db, user, None)
        return (
            "Weekly review",
            f"{r.tasks_completed} tasks completed, {len(r.tasks_unfinished)} unfinished, {r.study_minutes} min studied, "
            f"{r.expenses['expense']} {r.expenses['currency']} spent.",
            "/briefing?tab=weekly",
        )
    if kind == "learning_summary":
        o = learning_service.overview(db, user)
        return (
            "Learning summary",
            f"This week: {o.week_sessions} study sessions ({o.week_minutes} min), {o.week_practice} practice records, "
            f"{len(o.revisions_due)} revisions due, streak {o.streak_days} day(s).",
            "/learning",
        )
    b = briefing_service.daily_briefing(db, user)
    return "Daily briefing", briefing_service.summary_line(b), "/briefing"


def execute(db: Session, a: Automation, user: User, values: dict[str, str], run_key: str) -> str:
    """Runs the action. Returns a short result message."""
    cfg = a.action_config
    tz = user.preferences.timezone
    values = {"date": local_today(tz).isoformat(), **values}
    if a.action_type == "create_notification":
        title = render(cfg["title"], values)
        notify(
            db,
            user.id,
            "automation",
            title,
            render(cfg.get("body") or "", values) or None,
            "/automations",
            f"auto:{a.id}:{run_key}",
        )
        return f"Notification: {title}"
    if a.action_type == "create_task":
        due_in = cfg.get("due_in_days")
        task = task_service.create_task(
            db,
            user,
            {
                "title": render(cfg["title"], values)[:300],
                "priority": cfg.get("priority", "medium"),
                "due_date": local_today(tz) + timedelta(days=due_in) if due_in is not None else None,
            },
        )
        return f"Task created: {task.title}"
    if a.action_type == "create_reminder":
        r = Reminder(
            user_id=user.id,
            title=render(cfg["title"], values)[:300],
            remind_at=utcnow() + timedelta(minutes=int(cfg.get("remind_in_minutes", 60))),
        )
        db.add(r)
        return f"Reminder set: {r.title}"
    if a.action_type == "generate_summary":
        title, body, link = summary_text(db, user, cfg.get("kind", "daily_briefing"))
        notify(db, user.id, "automation", title, body, link, f"auto:{a.id}:{run_key}")
        return f"{title}: {body}"
    raise ValueError("Unknown action")


def run_once(
    db: Session, a: Automation, user: User, run_key: str, values: dict[str, str] | None = None
) -> AutomationRun | None:
    """Claims the run key and executes. Returns None if this key already ran."""
    run_id = _claim(db, a, run_key)
    if run_id is None:
        db.rollback()
        return None
    db.commit()
    run = db.get(AutomationRun, run_id)
    assert run is not None
    try:
        run.message = execute(db, a, user, values or {}, run_key)[:1000]
        run.status = "success"
    except Exception as exc:
        db.rollback()
        run = db.get(AutomationRun, run_id)
        assert run is not None
        run.status = "failed"
        run.message = f"{type(exc).__name__}: {exc}"[:1000]
        log.warning("automation_failed", automation_id=str(a.id))
    run.finished_at = utcnow()
    a = db.merge(a)
    a.last_run_at = run.finished_at
    a.run_count += 1
    db.commit()
    return run


def run_due_automations(db: Session) -> int:
    """Scheduler job for schedule, task_due and subscription_due triggers."""
    now = utcnow()
    count = 0
    scheduled = db.execute(
        select(Automation, User)
        .join(User, User.id == Automation.user_id)
        .where(Automation.enabled.is_(True), Automation.trigger_type == "schedule", Automation.next_run_at <= now)
        .limit(500)
    ).all()
    for a, user in scheduled:
        assert a.next_run_at
        slot = a.next_run_at
        if run_once(db, a, user, f"schedule:{slot.isoformat()}"):
            count += 1
        a = db.merge(a)
        a.next_run_at = next_schedule_run(a.trigger_config, user.preferences.timezone, max(now, slot))
        db.commit()

    due = db.execute(
        select(Automation, User)
        .join(User, User.id == Automation.user_id)
        .where(Automation.enabled.is_(True), Automation.trigger_type.in_(("task_due", "subscription_due")))
        .limit(500)
    ).all()
    for a, user in due:
        days = int(a.trigger_config.get("days_before", 1))
        target = local_today(user.preferences.timezone) + timedelta(days=days)
        if a.trigger_type == "task_due":
            q = select(Task).where(
                Task.user_id == user.id, Task.status.in_(("not_started", "in_progress")), Task.due_date == target
            )
            if a.trigger_config.get("high_priority_only"):
                q = q.where(Task.priority == "high")
            for t in db.scalars(q.limit(100)).all():
                vals = {"task_title": t.title, "due_date": target.isoformat(), "days": str(days)}
                if run_once(db, a, user, f"task:{t.id}:{target.isoformat()}", vals):
                    count += 1
        else:
            subs = db.scalars(
                select(Subscription)
                .where(
                    Subscription.user_id == user.id,
                    Subscription.is_active.is_(True),
                    Subscription.next_payment_date == target,
                )
                .limit(100)
            ).all()
            for s in subs:
                vals = {
                    "subscription_name": s.name,
                    "due_date": target.isoformat(),
                    "amount": f"{s.amount} {s.currency}",
                    "days": str(days),
                }
                if run_once(db, a, user, f"subscription:{s.id}:{target.isoformat()}", vals):
                    count += 1
    return count
