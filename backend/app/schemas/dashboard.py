from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.records import NoteRead, ReminderRead, TaskRead


class CurrencyTotal(BaseModel):
    currency: str
    total: Decimal
    count: int


class CategoryTotal(BaseModel):
    category: str
    currency: str
    total: Decimal


class ExpenseSummary(BaseModel):
    month: str  # YYYY-MM in the user's timezone
    totals: list[CurrencyTotal]
    by_category: list[CategoryTotal]


class DashboardSummary(BaseModel):
    today: date
    timezone: str
    tasks_due_today: list[TaskRead]
    tasks_due_today_count: int
    tasks_overdue_count: int
    tasks_completed_today_count: int
    tasks_open_count: int
    upcoming_reminders: list[ReminderRead]
    recent_notes: list[NoteRead]
    recently_completed_tasks: list[TaskRead]
    expenses_this_month: ExpenseSummary
