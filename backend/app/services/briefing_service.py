"""Daily briefing and weekly review, built only from the user's real records."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    BriefingDismissal,
    Interview,
    JobApplication,
    Notification,
    PracticeRecord,
    Project,
    Reminder,
    Skill,
    StudySession,
    Subscription,
    Task,
    Transaction,
    User,
    UserSettings,
)
from app.schemas.calendar import CalendarItem
from app.schemas.learning import SessionRead
from app.schemas.records import NotificationRead, ReminderRead, TaskRead
from app.services import calendar_service
from app.services.notifications import notify
from app.utils.time import local_day_bounds, local_today, user_zone, utcnow

OPEN = ("not_started", "in_progress")


class Deadline(BaseModel):
    key: str
    type: str
    title: str
    date: date
    url: str


class DailyBriefing(BaseModel):
    date: date
    events: list[CalendarItem]
    important_tasks: list[TaskRead]
    due_today: list[TaskRead]
    overdue_tasks: list[TaskRead]
    upcoming_deadlines: list[Deadline]
    reminders: list[ReminderRead]
    study_sessions: list[SessionRead]
    notifications: list[NotificationRead]
    dismissed: list[str]
    counts: dict[str, int]


class WeeklyReview(BaseModel):
    week_start: date
    week_end: date
    tasks_completed: int
    tasks_completed_list: list[TaskRead]
    tasks_unfinished: list[TaskRead]
    tasks_created: int
    focus_minutes: int
    study_sessions: int
    study_minutes: int
    practice_count: int
    skills: list[dict[str, Any]]
    expenses: dict[str, Any]
    upcoming_priorities: list[TaskRead]


def daily_briefing(db: Session, user: User) -> DailyBriefing:
    tz = user.preferences.timezone
    today = local_today(tz)
    start, end = local_day_bounds(today, tz)
    uid = user.id
    dismissed = set(
        db.scalars(
            select(BriefingDismissal.item_key).where(BriefingDismissal.user_id == uid, BriefingDismissal.day == today)
        ).all()
    )
    events = [calendar_service.to_item(o) for o in calendar_service.events_in_range(db, uid, start, end, tz)]
    base = (Task.user_id == uid, Task.status.in_(OPEN))
    due_today = db.scalars(
        select(Task).where(*base, Task.due_date == today).order_by(Task.due_time.nulls_last(), Task.priority).limit(20)
    ).all()
    overdue = db.scalars(select(Task).where(*base, Task.due_date < today).order_by(Task.due_date).limit(20)).all()
    important = db.scalars(
        select(Task)
        .where(*base, Task.priority == "high", (Task.due_date.is_(None)) | (Task.due_date > today))
        .order_by(Task.due_date.nulls_last())
        .limit(10)
    ).all()
    horizon = today + timedelta(days=7)
    deadlines: list[Deadline] = [
        Deadline(key=f"task:{t.id}", type="task", title=t.title, date=t.due_date, url=f"/my-day?task={t.id}")
        for t in db.scalars(
            select(Task).where(*base, Task.due_date > today, Task.due_date <= horizon).order_by(Task.due_date).limit(15)
        ).all()
        if t.due_date
    ]
    deadlines += [
        Deadline(
            key=f"project:{p.id}",
            type="project",
            title=p.name,
            date=p.deadline,
            url=f"/my-day?tab=projects&project={p.id}",
        )
        for p in db.scalars(
            select(Project).where(
                Project.user_id == uid,
                Project.status.in_(("active", "on_hold")),
                Project.deadline >= today,
                Project.deadline <= horizon,
            )
        ).all()
        if p.deadline
    ]
    deadlines += [
        Deadline(
            key=f"followup:{a.id}",
            type="follow_up",
            title=f"Follow up: {a.company}",
            date=a.follow_up_on,
            url="/learning?tab=career",
        )
        for a in db.scalars(
            select(JobApplication).where(
                JobApplication.user_id == uid,
                JobApplication.follow_up_on >= today,
                JobApplication.follow_up_on <= horizon,
                JobApplication.status.not_in(("rejected", "withdrawn", "accepted")),
            )
        ).all()
        if a.follow_up_on
    ]
    zone = user_zone(tz)
    deadlines += [
        Deadline(
            key=f"interview:{i.id}",
            type="interview",
            title=f"Interview: {a.company}",
            date=i.scheduled_at.astimezone(zone).date(),
            url="/learning?tab=career",
        )
        for i, a in db.execute(
            select(Interview, JobApplication)
            .join(JobApplication, JobApplication.id == Interview.application_id)
            .where(
                Interview.user_id == uid,
                Interview.outcome == "pending",
                Interview.scheduled_at >= start,
                Interview.scheduled_at < start + timedelta(days=8),
            )
        ).all()
    ]
    deadlines += [
        Deadline(
            key=f"subscription:{s.id}",
            type="subscription",
            title=f"{s.name} renews",
            date=s.next_payment_date,
            url="/finance?tab=subscriptions",
        )
        for s in db.scalars(
            select(Subscription).where(
                Subscription.user_id == uid,
                Subscription.is_active.is_(True),
                Subscription.next_payment_date >= today,
                Subscription.next_payment_date <= horizon,
            )
        ).all()
    ]
    deadlines.sort(key=lambda d: d.date)
    reminders = db.scalars(
        select(Reminder)
        .where(Reminder.user_id == uid, Reminder.is_done.is_(False), Reminder.remind_at < end)
        .order_by(Reminder.remind_at)
        .limit(15)
    ).all()
    sessions = db.scalars(
        select(StudySession)
        .where(
            StudySession.user_id == uid,
            StudySession.completed_at.is_(None),
            StudySession.scheduled_at < end,
            StudySession.scheduled_at >= start - timedelta(days=3),
        )
        .order_by(StudySession.scheduled_at)
        .limit(10)
    ).all()
    notifications = db.scalars(
        select(Notification)
        .where(Notification.user_id == uid, Notification.read_at.is_(None))
        .order_by(Notification.created_at.desc())
        .limit(5)
    ).all()

    def keep(key: str) -> bool:
        return key not in dismissed

    result = DailyBriefing(
        date=today,
        events=events,
        important_tasks=[TaskRead.model_validate(t) for t in important if keep(f"task:{t.id}")],
        due_today=[TaskRead.model_validate(t) for t in due_today],
        overdue_tasks=[TaskRead.model_validate(t) for t in overdue],
        upcoming_deadlines=[d for d in deadlines if keep(d.key)],
        reminders=[ReminderRead.model_validate(r) for r in reminders if keep(f"reminder:{r.id}")],
        study_sessions=[SessionRead.model_validate(s) for s in sessions if keep(f"study:{s.id}")],
        notifications=[NotificationRead.model_validate(n) for n in notifications],
        dismissed=sorted(dismissed),
        counts={},
    )
    result.counts = {
        "events": len(result.events),
        "due_today": len(result.due_today),
        "overdue": len(result.overdue_tasks),
        "important": len(result.important_tasks),
        "deadlines": len(result.upcoming_deadlines),
        "reminders": len(result.reminders),
        "study": len(result.study_sessions),
    }
    return result


def week_bounds(user: User, week_start: date | None) -> tuple[date, date]:
    today = local_today(user.preferences.timezone)
    first_day = 6 if user.preferences.week_starts_on == "sunday" else 0
    if week_start is None:
        delta = (today.weekday() - first_day) % 7
        week_start = today - timedelta(days=delta)
    return week_start, week_start + timedelta(days=6)


def weekly_review(db: Session, user: User, week_start: date | None) -> WeeklyReview:
    from app.models import FocusSession

    tz = user.preferences.timezone
    ws, we = week_bounds(user, week_start)
    start, _ = local_day_bounds(ws, tz)
    _, end = local_day_bounds(we, tz)
    uid = user.id
    completed = db.scalars(
        select(Task)
        .where(Task.user_id == uid, Task.status == "completed", Task.completed_at >= start, Task.completed_at < end)
        .order_by(Task.completed_at.desc())
    ).all()
    unfinished = db.scalars(
        select(Task)
        .where(Task.user_id == uid, Task.status.in_(OPEN), Task.due_date <= we)
        .order_by(Task.due_date)
        .limit(20)
    ).all()
    created = (
        db.scalar(select(func.count()).where(Task.user_id == uid, Task.created_at >= start, Task.created_at < end)) or 0
    )
    focus = db.scalar(
        select(func.coalesce(func.sum(FocusSession.duration_seconds), 0)).where(
            FocusSession.user_id == uid,
            FocusSession.kind == "focus",
            FocusSession.started_at >= start,
            FocusSession.started_at < end,
        )
    )
    s_count, s_min = db.execute(
        select(func.count(), func.coalesce(func.sum(StudySession.actual_minutes), 0)).where(
            StudySession.user_id == uid, StudySession.completed_at >= start, StudySession.completed_at < end
        )
    ).one()
    practice = (
        db.scalar(
            select(func.count()).where(
                PracticeRecord.user_id == uid, PracticeRecord.practiced_on >= ws, PracticeRecord.practiced_on <= we
            )
        )
        or 0
    )
    skills = [
        {
            "name": s.name,
            "current_level": s.current_level,
            "target_level": s.target_level,
            "progress": round(min(100, s.current_level / s.target_level * 100)),
        }
        for s in db.scalars(select(Skill).where(Skill.user_id == uid).order_by(Skill.name).limit(12)).all()
    ]
    cur = user.preferences.default_currency
    rows = db.execute(
        select(Transaction.kind, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == uid,
            Transaction.currency == cur,
            Transaction.spent_on >= ws,
            Transaction.spent_on <= we,
        )
        .group_by(Transaction.kind)
    ).all()
    totals = {k: Decimal(v) for k, v in rows}
    top = db.execute(
        select(Transaction.category, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == uid,
            Transaction.kind == "expense",
            Transaction.currency == cur,
            Transaction.spent_on >= ws,
            Transaction.spent_on <= we,
        )
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
        .limit(3)
    ).all()
    upcoming = db.scalars(
        select(Task)
        .where(Task.user_id == uid, Task.status.in_(OPEN), Task.due_date > we, Task.due_date <= we + timedelta(days=7))
        .order_by(Task.priority, Task.due_date)
        .limit(10)
    ).all()
    return WeeklyReview(
        week_start=ws,
        week_end=we,
        tasks_completed=len(completed),
        tasks_completed_list=[TaskRead.model_validate(t) for t in completed[:15]],
        tasks_unfinished=[TaskRead.model_validate(t) for t in unfinished],
        tasks_created=created,
        focus_minutes=int(focus or 0) // 60,
        study_sessions=int(s_count),
        study_minutes=int(s_min),
        practice_count=practice,
        skills=skills,
        expenses={
            "currency": cur,
            "expense": str(totals.get("expense", Decimal(0))),
            "income": str(totals.get("income", Decimal(0))),
            "top_categories": [{"category": c, "total": str(t)} for c, t in top],
        },
        upcoming_priorities=[TaskRead.model_validate(t) for t in upcoming],
    )


def summary_line(b: DailyBriefing) -> str:
    parts = []
    c = b.counts
    if c["events"]:
        parts.append(f"{c['events']} event{'s' * (c['events'] > 1)}")
    if c["due_today"]:
        parts.append(f"{c['due_today']} task{'s' * (c['due_today'] > 1)} due")
    if c["overdue"]:
        parts.append(f"{c['overdue']} overdue")
    if c["study"]:
        parts.append(f"{c['study']} study session{'s' * (c['study'] > 1)}")
    if c["deadlines"]:
        parts.append(f"{c['deadlines']} upcoming deadline{'s' * (c['deadlines'] > 1)}")
    return ("Today: " + ", ".join(parts) + ".") if parts else "Nothing scheduled today."


def scan_briefings(db: Session) -> int:
    """Creates the automatic daily briefing / weekly review notification at the chosen local time."""
    n = 0
    rows = db.execute(
        select(User, UserSettings)
        .join(UserSettings, UserSettings.user_id == User.id)
        .where(
            (UserSettings.briefing_daily_enabled.is_(True)) | (UserSettings.weekly_review_enabled.is_(True)),
            User.is_active.is_(True),
        )
        .limit(5000)
    ).all()
    now = utcnow()
    for user, settings in rows:
        zone = user_zone(user.preferences.timezone)
        local = now.astimezone(zone)
        try:
            hh, mm = (int(x) for x in settings.briefing_time.split(":"))
        except ValueError:
            hh, mm = 8, 0
        due = datetime.combine(local.date(), time(hh, mm), tzinfo=zone)
        if local < due or local - due > timedelta(hours=6):
            continue
        if settings.briefing_daily_enabled:
            b = daily_briefing(db, user)
            if notify(
                db,
                user.id,
                "briefing",
                "Your daily briefing",
                summary_line(b),
                "/briefing",
                f"briefing:{local.date().isoformat()}",
            ):
                n += 1
        if settings.weekly_review_enabled and local.weekday() == settings.weekly_review_day:
            ws, _ = week_bounds(user, None)
            r = weekly_review(db, user, ws)
            body = f"{r.tasks_completed} tasks completed, {r.study_minutes} min studied, {len(r.tasks_unfinished)} still open."
            if notify(
                db,
                user.id,
                "briefing",
                "Your weekly review is ready",
                body,
                "/briefing?tab=weekly",
                f"weekly:{ws.isoformat()}",
            ):
                n += 1
    db.commit()
    return n
