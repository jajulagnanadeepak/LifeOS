from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Reminder
from app.services.reminder_scanner import scan_due_reminders
from tests.conftest import auth_header, register


def test_task_lifecycle_and_dashboard(client: TestClient) -> None:
    h = auth_header(register(client, timezone="Asia/Kolkata")["access_token"])
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    t1 = client.post(
        "/api/v1/tasks", headers=h, json={"title": "Pay rent", "due_date": today.isoformat(), "priority": "high"}
    ).json()
    client.post(
        "/api/v1/tasks", headers=h, json={"title": "Old thing", "due_date": (today - timedelta(days=2)).isoformat()}
    )
    client.post("/api/v1/tasks", headers=h, json={"title": "Someday"})

    assert client.get("/api/v1/tasks", headers=h, params={"view": "today"}).json()["total"] == 1
    assert client.get("/api/v1/tasks", headers=h, params={"view": "overdue"}).json()["total"] == 1

    dash = client.get("/api/v1/dashboard/summary", headers=h).json()
    assert dash["timezone"] == "Asia/Kolkata"
    assert dash["today"] == today.isoformat()
    assert dash["tasks_due_today_count"] == 1 and dash["tasks_overdue_count"] == 1 and dash["tasks_open_count"] == 3

    done = client.patch(f"/api/v1/tasks/{t1['id']}", headers=h, json={"completed": True}).json()
    assert done["completed_at"] is not None
    dash = client.get("/api/v1/dashboard/summary", headers=h).json()
    assert dash["tasks_completed_today_count"] == 1
    assert dash["recently_completed_tasks"][0]["title"] == "Pay rent"
    reopened = client.patch(f"/api/v1/tasks/{t1['id']}", headers=h, json={"completed": False}).json()
    assert reopened["completed_at"] is None
    assert client.delete(f"/api/v1/tasks/{t1['id']}", headers=h).status_code == 204


def test_expense_defaults_and_monthly_summary(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/preferences", headers=h, json={"default_currency": "INR"})
    e = client.post(
        "/api/v1/expenses", headers=h, json={"description": "Lunch", "amount": "250.00", "category": "food"}
    )
    assert e.status_code == 201 and e.json()["currency"] == "INR"
    client.post("/api/v1/expenses", headers=h, json={"description": "Book", "amount": "10.5", "currency": "USD"})
    client.post(
        "/api/v1/expenses", headers=h, json={"description": "Last year", "amount": "99", "spent_on": "2020-01-01"}
    )
    totals = client.get("/api/v1/dashboard/summary", headers=h).json()["expenses_this_month"]["totals"]
    by_cur = {t["currency"]: t for t in totals}
    assert by_cur["INR"]["total"] == "250.00" and by_cur["INR"]["count"] == 1
    assert by_cur["USD"]["total"] == "10.50"
    cats = client.get("/api/v1/dashboard/summary", headers=h).json()["expenses_this_month"]["by_category"]
    assert {"category": "food", "currency": "INR", "total": "250.00"} in cats
    assert client.post("/api/v1/expenses", headers=h, json={"description": "Neg", "amount": "-1"}).status_code == 422


def test_notes_ideas_and_search(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    client.post("/api/v1/notes", headers=h, json={"title": "Trip plan", "content": "Visit the Himalayas in May"})
    client.post("/api/v1/notes", headers=h, json={"kind": "idea", "title": "App for plants"})
    client.post("/api/v1/tasks", headers=h, json={"title": "Book Himalayas tickets"})
    assert client.get("/api/v1/notes", headers=h, params={"kind": "idea"}).json()["total"] == 1
    res = client.get("/api/v1/search", headers=h, params={"q": "himalaya"}).json()
    assert res["total"] == 2
    assert {g["type"] for g in res["groups"]} == {"task", "note"}
    note_hit = next(g for g in res["groups"] if g["type"] == "note")["items"][0]
    assert "Himalayas" in note_hit["snippet"]
    # LIKE wildcards are escaped.
    assert client.get("/api/v1/search", headers=h, params={"q": "%"}).json()["total"] == 0


def test_reminder_requires_timezone_and_scanner_notifies(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    naive = client.post("/api/v1/reminders", headers=h, json={"title": "x", "remind_at": "2099-01-01T09:00:00"})
    assert naive.status_code == 422
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    client.post("/api/v1/reminders", headers=h, json={"title": "Call mom", "remind_at": past})
    client.post("/api/v1/reminders", headers=h, json={"title": "Later", "remind_at": "2099-01-01T09:00:00+05:30"})
    assert scan_due_reminders(db) == 1
    assert scan_due_reminders(db) == 0  # idempotent
    assert db.query(Reminder).filter(Reminder.notified_at.is_not(None)).count() == 1
    assert client.get("/api/v1/notifications/unread-count", headers=h).json()["count"] == 1
    notes = client.get("/api/v1/notifications", headers=h).json()["items"]
    assert notes[0]["title"] == "Call mom"
    client.post("/api/v1/notifications/read-all", headers=h)
    assert client.get("/api/v1/notifications/unread-count", headers=h).json()["count"] == 0


def test_preferences_and_settings_validation(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    ok = client.patch(
        "/api/v1/users/me/preferences",
        headers=h,
        json={"theme": "dark", "timezone": "Europe/Berlin", "hidden_dashboard_widgets": ["learning"]},
    )
    assert ok.status_code == 200 and ok.json()["theme"] == "dark"
    assert client.patch("/api/v1/users/me/preferences", headers=h, json={"timezone": "Mars/Base"}).status_code == 422
    assert client.patch("/api/v1/users/me/preferences", headers=h, json={"theme": "neon"}).status_code == 422
    s = client.patch("/api/v1/users/me/settings", headers=h, json={"notify_email": True}).json()
    assert s["notify_email"] is True
    sessions = client.get("/api/v1/auth/sessions", headers=h).json()
    assert len(sessions) == 1 and sessions[0]["current"] is True


def test_pagination_bounds(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    for i in range(5):
        client.post("/api/v1/tasks", headers=h, json={"title": f"t{i}", "due_date": date(2030, 1, i + 1).isoformat()})
    page = client.get("/api/v1/tasks", headers=h, params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 5 and len(page["items"]) == 2 and page["items"][0]["title"] == "t2"
    assert client.get("/api/v1/tasks", headers=h, params={"limit": 500}).status_code == 422
