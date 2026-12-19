"""Task rules shared by the API, AI actions, automations and idea conversion.

Recurring tasks: completing an instance creates the next one. The partial unique index
`uq_tasks_series_due (series_id, due_date)` plus ON CONFLICT DO NOTHING guarantees that
repeated completions, retries or the scheduler's catch-up job never create duplicates.
"""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.models import Task, User
from app.utils.recurrence import Rule, next_after
from app.utils.time import utcnow

COPY_FIELDS = ("title", "description", "priority", "category", "tags", "project_id", "due_time", "recurrence")


def normalize_values(values: dict[str, Any], task: Task | None = None) -> dict[str, Any]:
    """Maps Phase 1 `completed` and the `status` field onto completed_at; resets reminder state."""
    if "completed" in values:
        done = values.pop("completed")
        if done is not None:
            values["status"] = "completed" if done else "not_started"
    if "status" in values and values["status"] is not None:
        if values["status"] == "completed":
            values["completed_at"] = (task.completed_at if task else None) or utcnow()
        elif values["status"] in ("not_started", "in_progress"):
            values["completed_at"] = None
    if "recurrence" in values and values["recurrence"] is not None:
        rec = values["recurrence"]
        if hasattr(rec, "model_dump"):
            rec = rec.model_dump(mode="json")
        due = values.get("due_date") or (task.due_date if task else None)
        rec["anchor"] = rec.get("anchor") or (due.isoformat() if due else None)
        values["recurrence"] = rec
    if "remind_at" in values:
        values["reminder_notified_at"] = None
    return values


def spawn_next(db: Session, task: Task) -> Task | None:
    """Creates the next instance of a recurring task. Idempotent. Caller commits."""
    rule = Rule.from_json(task.recurrence)
    if rule is None or task.due_date is None:
        return None
    if task.series_id is None:
        task.series_id = task.id
        db.flush()
    anchor_raw = (task.recurrence or {}).get("anchor")
    from datetime import date

    anchor = date.fromisoformat(anchor_raw) if anchor_raw else task.due_date
    nxt = next_after(rule, anchor, task.due_date)
    if nxt is None:
        return None
    values: dict[str, Any] = {f: getattr(task, f) for f in COPY_FIELDS}
    values.update(
        id=uuid.uuid4(),
        user_id=task.user_id,
        status="not_started",
        series_id=task.series_id,
        due_date=nxt,
        completed_at=None,
        reminder_notified_at=None,
        remind_at=task.remind_at + (nxt - task.due_date) if task.remind_at else None,
    )
    stmt = (
        insert(Task)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["series_id", "due_date"], index_where=Task.series_id.is_not(None))
        .returning(Task.id)
    )
    new_id = db.scalar(stmt)
    return db.get(Task, new_id) if new_id else None


def roll_recurring_tasks(db: Session, limit: int = 500) -> int:
    """Scheduler catch-up: completed recurring instances whose successor is missing
    (e.g. restored from a backup) get their next instance. Safe to run any number of times."""
    later = aliased(Task)
    rows = db.scalars(
        select(Task)
        .where(
            Task.status == "completed",
            Task.recurrence.is_not(None),
            Task.due_date.is_not(None),
            ~exists().where(
                and_(
                    later.series_id == Task.series_id,
                    later.due_date > Task.due_date,
                )
            ),
        )
        .limit(limit)
    ).all()
    created = 0
    for t in rows:
        if spawn_next(db, t):
            created += 1
    db.commit()
    return created


def create_task(db: Session, user: User, values: dict[str, Any]) -> Task:
    values = normalize_values(dict(values))
    task = Task(user_id=user.id, **values)
    db.add(task)
    db.flush()
    if task.status == "completed":
        spawn_next(db, task)
    db.commit()
    db.refresh(task)
    return task


def duplicate_task(db: Session, task: Task) -> Task:
    copy = Task(
        user_id=task.user_id,
        title=f"{task.title} (copy)"[:300],
        description=task.description,
        priority=task.priority,
        category=task.category,
        tags=list(task.tags or []),
        project_id=task.project_id,
        due_date=task.due_date,
        due_time=task.due_time,
        remind_at=task.remind_at if task.remind_at and task.remind_at > utcnow() else None,
        status="not_started",
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return copy


def shift_days(n: int) -> timedelta:
    return timedelta(days=n)
