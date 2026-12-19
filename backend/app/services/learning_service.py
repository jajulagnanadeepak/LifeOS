"""Learning and career rules: completing sessions, spaced revisions, overview, reminders."""

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Interview,
    JobApplication,
    LearningGoal,
    PracticeRecord,
    Skill,
    StudySession,
    User,
)
from app.schemas.learning import GoalRead, LearningOverview, SessionRead, SkillRead
from app.services.notifications import notify
from app.utils.time import local_day_bounds, local_today, user_zone, utcnow

REVISION_DAYS = (1, 3, 7)  # simple spaced repetition


def complete_session(
    db: Session, session: StudySession, *, actual_minutes: int | None, notes: str | None, schedule_revisions: bool
) -> list[StudySession]:
    """Marks a session done and (optionally) schedules revisions at +1, +3 and +7 days.
    Revisions are unique per (session, step), so repeating the call creates nothing new."""
    if session.completed_at is None:
        session.completed_at = utcnow()
    if actual_minutes is not None:
        session.actual_minutes = actual_minutes
    elif session.actual_minutes is None:
        session.actual_minutes = session.duration_minutes
    if notes is not None:
        session.notes = notes
    created: list[StudySession] = []
    if schedule_revisions and not session.is_revision:
        base = session.scheduled_at or session.completed_at
        for step, days in enumerate(REVISION_DAYS, 1):
            stmt = (
                insert(StudySession)
                .values(
                    user_id=session.user_id,
                    title=f"Revise: {session.title}"[:200],
                    plan_id=session.plan_id,
                    skill_id=session.skill_id,
                    goal_id=session.goal_id,
                    scheduled_at=base + timedelta(days=days),
                    duration_minutes=max(10, session.duration_minutes // 2),
                    is_revision=True,
                    revision_of_id=session.id,
                    revision_step=step,
                )
                .on_conflict_do_nothing(index_elements=["revision_of_id", "revision_step"])
                .returning(StudySession.id)
            )
            new_id = db.scalar(stmt)
            if new_id:
                obj = db.get(StudySession, new_id)
                if obj:
                    created.append(obj)
    db.commit()
    return created


def overview(db: Session, user: User) -> LearningOverview:
    tz = user.preferences.timezone
    today = local_today(tz)
    week_start, _ = local_day_bounds(today - timedelta(days=today.weekday()), tz)
    _, day_end = local_day_bounds(today, tz)
    now = utcnow()
    skills = db.scalars(select(Skill).where(Skill.user_id == user.id).order_by(Skill.name)).all()
    goals = db.scalars(
        select(LearningGoal)
        .where(LearningGoal.user_id == user.id, LearningGoal.status == "active")
        .order_by(LearningGoal.target_date.nulls_last())
        .limit(10)
    ).all()
    sessions_q = select(func.count(), func.coalesce(func.sum(StudySession.actual_minutes), 0)).where(
        StudySession.user_id == user.id, StudySession.completed_at >= week_start
    )
    week_sessions, week_minutes = db.execute(sessions_q).one()
    week_practice = db.scalar(
        select(func.count()).where(
            PracticeRecord.user_id == user.id, PracticeRecord.practiced_on >= today - timedelta(days=today.weekday())
        )
    )
    upcoming = db.scalars(
        select(StudySession)
        .where(
            StudySession.user_id == user.id,
            StudySession.completed_at.is_(None),
            StudySession.is_revision.is_(False),
            StudySession.scheduled_at >= now - timedelta(hours=1),
        )
        .order_by(StudySession.scheduled_at)
        .limit(8)
    ).all()
    revisions = db.scalars(
        select(StudySession)
        .where(
            StudySession.user_id == user.id,
            StudySession.completed_at.is_(None),
            StudySession.is_revision.is_(True),
            StudySession.scheduled_at < day_end,
        )
        .order_by(StudySession.scheduled_at)
        .limit(10)
    ).all()
    # Streak: consecutive days (ending today/yesterday) with a completed session or a practice record.
    zone = user_zone(tz)
    since = today - timedelta(days=90)
    since_start, _ = local_day_bounds(since, tz)
    days = {
        d.astimezone(zone).date()
        for d in db.scalars(
            select(StudySession.completed_at).where(
                StudySession.user_id == user.id, StudySession.completed_at >= since_start
            )
        ).all()
        if d
    }
    days |= set(
        db.scalars(
            select(PracticeRecord.practiced_on).where(
                PracticeRecord.user_id == user.id, PracticeRecord.practiced_on >= since
            )
        ).all()
    )
    streak, cursor = 0, today if today in days else today - timedelta(days=1)
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    recent_sessions = db.scalars(
        select(StudySession)
        .where(StudySession.user_id == user.id, StudySession.completed_at.is_not(None))
        .order_by(StudySession.completed_at.desc())
        .limit(8)
    ).all()
    recent_practice = db.scalars(
        select(PracticeRecord)
        .where(PracticeRecord.user_id == user.id)
        .order_by(PracticeRecord.created_at.desc())
        .limit(8)
    ).all()
    history: list[dict[str, Any]] = [
        {
            "type": "session",
            "id": str(s.id),
            "title": s.title,
            "at": s.completed_at.isoformat() if s.completed_at else None,
            "minutes": s.actual_minutes,
        }
        for s in recent_sessions
    ] + [
        {
            "type": "practice",
            "id": str(p.id),
            "title": p.title,
            "at": p.created_at.isoformat(),
            "minutes": p.time_spent_minutes,
            "status": p.status,
        }
        for p in recent_practice
    ]
    history.sort(key=lambda h: str(h.get("at") or ""), reverse=True)
    return LearningOverview(
        skills=[SkillRead.model_validate(s) for s in skills],
        active_goals=[GoalRead.model_validate(g) for g in goals],
        week_sessions=int(week_sessions),
        week_minutes=int(week_minutes),
        week_practice=int(week_practice or 0),
        streak_days=streak,
        upcoming_sessions=[SessionRead.model_validate(s) for s in upcoming],
        revisions_due=[SessionRead.model_validate(s) for s in revisions],
        recent_history=history[:10],
    )


def scan_study_reminders(db: Session) -> int:
    """Notifies when a scheduled study session (or revision) starts."""
    now = utcnow()
    rows = db.scalars(
        select(StudySession)
        .where(
            StudySession.completed_at.is_(None),
            StudySession.reminder_notified_at.is_(None),
            StudySession.scheduled_at <= now,
            StudySession.scheduled_at > now - timedelta(hours=12),
        )
        .with_for_update(skip_locked=True)
        .limit(200)
    ).all()
    n = 0
    for s in rows:
        assert s.scheduled_at
        label = "Revision time" if s.is_revision else "Study session"
        if notify(
            db,
            s.user_id,
            "study",
            f"{label}: {s.title}",
            f"{s.duration_minutes} min planned",
            "/learning?tab=sessions",
            f"study:{s.id}:{s.scheduled_at.isoformat()}",
        ):
            n += 1
        s.reminder_notified_at = now
    db.commit()
    return n


def scan_career_reminders(db: Session) -> int:
    """Follow-ups due today and interviews tomorrow (in each user's time zone)."""
    n = 0
    today_utc = utcnow().date()
    apps = db.execute(
        select(JobApplication, User)
        .join(User, User.id == JobApplication.user_id)
        .where(
            JobApplication.follow_up_on >= today_utc - timedelta(days=1),
            JobApplication.follow_up_on <= today_utc + timedelta(days=1),
            JobApplication.status.not_in(("rejected", "withdrawn", "accepted")),
        )
        .limit(1000)
    ).all()
    for a, user in apps:
        if a.follow_up_on == local_today(user.preferences.timezone) and notify(
            db,
            user.id,
            "career",
            f"Follow up with {a.company}",
            f"{a.role} application",
            "/learning?tab=career",
            f"followup:{a.id}:{a.follow_up_on}",
        ):
            n += 1
    now = utcnow()
    interviews = db.execute(
        select(Interview, JobApplication)
        .join(JobApplication, JobApplication.id == Interview.application_id)
        .where(
            Interview.outcome == "pending",
            Interview.scheduled_at > now,
            Interview.scheduled_at <= now + timedelta(hours=24),
        )
        .limit(1000)
    ).all()
    for iv, a in interviews:
        if notify(
            db,
            iv.user_id,
            "career",
            f"Interview with {a.company} within 24 hours",
            f"{iv.round} · {a.role}",
            "/learning?tab=career",
            f"interview:{iv.id}:{iv.scheduled_at.isoformat()}",
        ):
            n += 1
    db.commit()
    return n
