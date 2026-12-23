"""Builds the Home dashboard from the authenticated user's real records."""

from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import Note, Reminder, Task, User
from app.models import Transaction as Expense
from app.schemas.dashboard import CategoryTotal, CurrencyTotal, DashboardSummary, ExpenseSummary
from app.schemas.records import NoteRead, ReminderRead, TaskRead
from app.utils.time import local_day_bounds, local_today, utcnow


def build_summary(db: Session, user: User) -> DashboardSummary:
    tz = user.preferences.timezone
    today = local_today(tz)
    start, end = local_day_bounds(today, tz)
    owner = Task.user_id == user.id
    open_ = Task.status.in_(("not_started", "in_progress"))

    due_today = db.scalars(
        select(Task).where(owner, open_, Task.due_date == today).order_by(Task.priority.desc()).limit(8)
    ).all()

    upcoming = db.scalars(
        select(Reminder)
        .where(Reminder.user_id == user.id, Reminder.is_done.is_(False), Reminder.remind_at >= utcnow())
        .order_by(Reminder.remind_at)
        .limit(5)
    ).all()

    notes = db.scalars(select(Note).where(Note.user_id == user.id).order_by(Note.updated_at.desc()).limit(5)).all()

    completed_recent = db.scalars(
        select(Task).where(owner, Task.completed_at.is_not(None)).order_by(Task.completed_at.desc()).limit(5)
    ).all()

    month_start = date(today.year, today.month, 1)
    next_month = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    in_month = (
        Expense.user_id == user.id,
        Expense.kind == "expense",
        Expense.spent_on >= month_start,
        Expense.spent_on < next_month,
    )
    rows = db.execute(
        select(Expense.currency, func.sum(Expense.amount), func.count())
        .where(*in_month)
        .group_by(Expense.currency)
        .order_by(func.sum(Expense.amount).desc())
    ).all()

    cat_rows = db.execute(
        select(Expense.category, Expense.currency, func.sum(Expense.amount))
        .where(*in_month)
        .group_by(Expense.category, Expense.currency)
        .order_by(func.sum(Expense.amount).desc())
    ).all()

    # One pass over the user's tasks instead of four COUNT queries.
    counts = db.execute(
        select(
            func.count().filter(open_, Task.due_date == today).label("due_today"),
            func.count().filter(open_, Task.due_date < today).label("overdue"),
            func.count().filter(and_(Task.completed_at >= start, Task.completed_at < end)).label("completed_today"),
            func.count().filter(open_).label("open"),
        ).where(owner)
    ).one()

    return DashboardSummary(
        today=today,
        timezone=tz,
        tasks_due_today=[TaskRead.model_validate(t) for t in due_today],
        tasks_due_today_count=counts.due_today,
        tasks_overdue_count=counts.overdue,
        tasks_completed_today_count=counts.completed_today,
        tasks_open_count=counts.open,
        upcoming_reminders=[ReminderRead.model_validate(r) for r in upcoming],
        recent_notes=[NoteRead.model_validate(n) for n in notes],
        recently_completed_tasks=[TaskRead.model_validate(t) for t in completed_recent],
        expenses_this_month=ExpenseSummary(
            month=f"{today.year:04d}-{today.month:02d}",
            totals=[CurrencyTotal(currency=c, total=Decimal(s), count=n) for c, s, n in rows],
            by_category=[CategoryTotal(category=k, currency=c, total=Decimal(s)) for k, c, s in cat_rows],
        ),
    )
