"""Recurrence rules and idempotent recurring-task generation."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Task
from app.services.task_service import roll_recurring_tasks
from app.utils.recurrence import Rule, add_months, next_after, occurrences
from tests.conftest import auth_header, register


def test_daily_interval_and_until() -> None:
    r = Rule.from_json({"freq": "daily", "interval": 2, "until": "2027-01-09"})
    assert r is not None
    assert list(occurrences(r, date(2027, 1, 1))) == [date(2027, 1, d) for d in (1, 3, 5, 7, 9)]
    assert next_after(r, date(2027, 1, 1), date(2027, 1, 4)) == date(2027, 1, 5)
    assert next_after(r, date(2027, 1, 1), date(2027, 1, 9)) is None


def test_weekly_weekdays() -> None:
    r = Rule.from_json({"freq": "weekly", "weekdays": [0, 2]})  # Mon, Wed
    assert r is not None
    got = list(occurrences(r, date(2027, 1, 4), end=date(2027, 1, 17)))  # 2027-01-04 is a Monday
    assert got == [date(2027, 1, 4), date(2027, 1, 6), date(2027, 1, 11), date(2027, 1, 13)]


def test_monthly_clamps_to_month_end() -> None:
    r = Rule.from_json({"freq": "monthly"})
    assert r is not None
    got = list(occurrences(r, date(2027, 1, 31), end=date(2027, 5, 31)))
    assert got == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30), date(2027, 5, 31)]
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)  # leap year


def test_yearly_and_start_window() -> None:
    r = Rule.from_json({"freq": "yearly"})
    assert r is not None
    assert list(occurrences(r, date(2024, 2, 29), start=date(2026, 1, 1), end=date(2028, 12, 31))) == [
        date(2026, 2, 28),
        date(2027, 2, 28),
        date(2028, 2, 29),
    ]


def test_completing_recurring_task_creates_exactly_one_next_instance(client: TestClient, db: Session) -> None:
    h = auth_header(register(client, timezone="Asia/Kolkata")["access_token"])
    today = date.today()
    t = client.post(
        "/api/v1/tasks",
        headers=h,
        json={
            "title": "Water plants",
            "due_date": today.isoformat(),
            "recurrence": {"freq": "weekly"},
            "tags": ["Home"],
        },
    )
    assert t.status_code == 201, t.text
    task = t.json()
    assert task["recurrence"]["freq"] == "weekly" and task["tags"] == ["home"]

    # Complete, reopen and complete again: still exactly one next instance.
    for completed in (True, False, True):
        assert client.patch(f"/api/v1/tasks/{task['id']}", headers=h, json={"completed": completed}).status_code == 200
    rows = db.scalars(select(Task).where(Task.title == "Water plants").order_by(Task.due_date)).all()
    assert [r.due_date for r in rows] == [today, today + timedelta(days=7)]
    nxt = rows[1]
    assert nxt.status == "not_started" and nxt.series_id == rows[0].id and nxt.tags == ["home"]

    # The scheduler's catch-up job is idempotent too.
    assert roll_recurring_tasks(db) == 0
    assert roll_recurring_tasks(db) == 0
    assert db.scalar(select(func.count()).select_from(Task)) == 2


def test_catch_up_job_creates_missing_successor_once(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    t = client.post(
        "/api/v1/tasks",
        headers=h,
        json={"title": "Report", "due_date": "2027-03-31", "recurrence": {"freq": "monthly"}},
    ).json()
    # Simulate a completed instance that never spawned a successor (e.g. imported data).
    row = db.get(Task, __import__("uuid").UUID(t["id"]))
    assert row is not None
    row.status = "completed"
    db.commit()
    assert roll_recurring_tasks(db) == 1
    assert roll_recurring_tasks(db) == 0
    dates = sorted(d for d in db.scalars(select(Task.due_date)).all() if d)
    assert dates == [date(2027, 3, 31), date(2027, 4, 30)]


def test_recurring_task_requires_due_date(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    r = client.post("/api/v1/tasks", headers=h, json={"title": "x", "recurrence": {"freq": "daily"}})
    assert r.status_code == 422


def test_reminder_moves_with_recurring_instance(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    t = client.post(
        "/api/v1/tasks",
        headers=h,
        json={
            "title": "Standup",
            "due_date": "2027-01-04",
            "recurrence": {"freq": "daily"},
            "remind_at": "2027-01-04T08:45:00+05:30",
        },
    ).json()
    client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"status": "completed"})
    nxt = db.scalars(select(Task).where(Task.due_date == date(2027, 1, 5))).one()
    assert nxt.remind_at is not None
    assert nxt.remind_at.astimezone(ZoneInfo("Asia/Kolkata")).isoformat() == "2027-01-05T08:45:00+05:30"
