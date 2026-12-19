"""Data export foundation: a JSON snapshot of everything the user owns."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Note, Reminder, Task, User
from app.models import Transaction as Expense
from app.schemas.records import ExpenseRead, NoteRead, ReminderRead, TaskRead
from app.schemas.user import PreferencesRead, SettingsRead, UserRead
from app.utils.time import utcnow


def export_user_data(db: Session, user: User) -> dict[str, Any]:
    def rows(model: Any) -> list[Any]:
        return list(db.scalars(select(model).where(model.user_id == user.id)).all())

    return {
        "format": "lifeos-export",
        "version": 1,
        "exported_at": utcnow().isoformat(),
        "profile": UserRead.model_validate(user).model_dump(mode="json"),
        "preferences": PreferencesRead.model_validate(user.preferences).model_dump(mode="json"),
        "settings": SettingsRead.model_validate(user.settings).model_dump(mode="json"),
        "tasks": [TaskRead.model_validate(r).model_dump(mode="json") for r in rows(Task)],
        "notes": [NoteRead.model_validate(r).model_dump(mode="json") for r in rows(Note)],
        "reminders": [ReminderRead.model_validate(r).model_dump(mode="json") for r in rows(Reminder)],
        "expenses": [
            ExpenseRead.model_validate(r).model_dump(mode="json") for r in rows(Expense) if r.kind == "expense"
        ],
    }
