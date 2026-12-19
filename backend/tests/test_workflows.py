"""The seven Phase 2 end-to-end workflows, exercised through the HTTP API against a real
PostgreSQL database (browser-level coverage lives in the frontend tests)."""

import io
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Notification, Task
from app.services.reminder_scanner import scan_task_reminders
from app.services.task_service import roll_recurring_tasks
from tests.conftest import FakeAI, auth_header


def _signup_and_login(client: TestClient) -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "flow@example.com", "password": "Flow12345", "full_name": "Flo W", "timezone": "UTC"},
    )
    assert r.status_code == 201
    client.cookies.clear()
    r = client.post("/api/v1/auth/login", json={"email": "flow@example.com", "password": "Flow12345"})
    assert r.status_code == 200
    return auth_header(r.json()["access_token"])


def test_workflow1_register_login_task_reminder_complete_dashboard(client: TestClient, db: Session) -> None:
    h = _signup_and_login(client)
    today = datetime.now(UTC).date().isoformat()
    t = client.post(
        "/api/v1/tasks", headers=h, json={"title": "Pay electricity bill", "due_date": today, "priority": "high"}
    ).json()
    remind = (datetime.now(UTC) - timedelta(seconds=30)).isoformat()
    assert client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"remind_at": remind}).status_code == 200
    assert scan_task_reminders(db) == 1
    assert client.get("/api/v1/notifications/unread-count", headers=h).json()["count"] == 1
    dash = client.get("/api/v1/dashboard/summary", headers=h).json()
    assert dash["tasks_due_today_count"] == 1 and dash["tasks_completed_today_count"] == 0
    client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"status": "completed"})
    dash = client.get("/api/v1/dashboard/summary", headers=h).json()
    assert dash["tasks_completed_today_count"] == 1 and dash["tasks_open_count"] == 0
    assert client.get("/api/v1/tasks/overview", headers=h).json()["completed_today"] == 1


def test_workflow2_note_document_search_open_ask_ai(client: TestClient, fake_ai: FakeAI) -> None:
    h = _signup_and_login(client)
    client.post("/api/v1/notes", headers=h, json={"title": "Lease", "content": "Landlord contact: Mr. Rao"})
    doc = client.post(
        "/api/v1/documents",
        headers=h,
        files={"file": ("lease.txt", io.BytesIO(b"The monthly rent is 25000 INR, due on the 5th."))},
    ).json()
    res = client.get("/api/v1/search", headers=h, params={"q": "rent"}).json()
    hit = next(i for g in res["groups"] if g["type"] == "document" for i in g["items"])
    assert hit["id"] == doc["id"] and "rent" in hit["snippet"]
    opened = client.get(f"/api/v1/documents/{hit['id']}/download", headers=h)
    assert opened.status_code == 200 and b"25000" in opened.content
    client.patch("/api/v1/users/me/settings", headers=h, json={"privacy_ai_use_personal_data": True})
    conv = client.post(
        "/api/v1/ai/conversations", headers=h, json={"mode": "documents", "document_ids": [doc["id"]]}
    ).json()
    fake_ai.replies = ["Your rent is 25000 INR, due on the 5th [S1]."]
    msg = client.post(
        f"/api/v1/ai/conversations/{conv['id']}/messages", headers=h, json={"content": "When is rent due?"}
    ).json()
    assert msg["sources"][0]["id"] == doc["id"]
    assert "25000" in fake_ai.calls[-1]["messages"][-1].content


def test_workflow3_event_linked_task_upcoming_schedule(client: TestClient) -> None:
    h = _signup_and_login(client)
    t = client.post("/api/v1/tasks", headers=h, json={"title": "Prepare slides"}).json()
    start = (datetime.now(UTC) + timedelta(days=1)).replace(microsecond=0)
    ev = client.post(
        "/api/v1/events",
        headers=h,
        json={
            "title": "Client presentation",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
            "task_id": t["id"],
        },
    ).json()
    assert ev["task_id"] == t["id"]
    up = client.get("/api/v1/events/upcoming", headers=h).json()
    assert up[0]["title"] == "Client presentation" and up[0]["task_id"] == t["id"]


def test_workflow4_income_expenses_budget_report(client: TestClient) -> None:
    h = _signup_and_login(client)
    client.post(
        "/api/v1/finance/transactions",
        headers=h,
        json={"kind": "income", "description": "Salary", "amount": "4000", "category": "salary"},
    )
    client.post(
        "/api/v1/finance/transactions", headers=h, json={"description": "Rent", "amount": "1500", "category": "bills"}
    )
    client.post(
        "/api/v1/finance/transactions", headers=h, json={"description": "Food", "amount": "300", "category": "food"}
    )
    client.post("/api/v1/finance/budgets", headers=h, json={"amount": "2000"})
    st = client.get("/api/v1/finance/budgets/status", headers=h).json()
    assert st[0]["category"] is None and st[0]["spent"] == "1800.00" and st[0]["utilization"] == 90.0
    s = client.get("/api/v1/finance/summary", headers=h).json()
    assert s["income"] == "4000.00" and s["expense"] == "1800.00" and s["net"] == "2200.00"
    cats = client.get("/api/v1/finance/reports/categories", headers=h).json()
    assert cats[0] == {"category": "bills", "total": "1500.00", "count": 1}


def test_workflow5_learning_goal_session_progress(client: TestClient) -> None:
    h = _signup_and_login(client)
    goal = client.post("/api/v1/learning/goals", headers=h, json={"title": "Learn Power BI basics"}).json()
    s = client.post(
        "/api/v1/learning/sessions",
        headers=h,
        json={"title": "DAX intro", "goal_id": goal["id"], "duration_minutes": 40, "completed": True},
    ).json()
    assert s["completed_at"] and s["actual_minutes"] == 40
    client.patch(f"/api/v1/learning/goals/{goal['id']}", headers=h, json={"progress": 25})
    ov = client.get("/api/v1/learning/overview", headers=h).json()
    assert ov["week_sessions"] == 1 and ov["week_minutes"] == 40 and ov["active_goals"][0]["progress"] == 25


def test_workflow6_recurring_reminder_scheduling_and_no_duplicates(client: TestClient, db: Session) -> None:
    h = _signup_and_login(client)
    today = datetime.now(UTC).date()
    remind = (datetime.now(UTC) - timedelta(seconds=10)).isoformat()
    t = client.post(
        "/api/v1/tasks",
        headers=h,
        json={
            "title": "Take vitamins",
            "due_date": today.isoformat(),
            "remind_at": remind,
            "recurrence": {"freq": "daily"},
        },
    ).json()
    for _ in range(3):
        scan_task_reminders(db)
        roll_recurring_tasks(db)
    assert db.scalar(select(func.count()).select_from(Notification)) == 1
    for _ in range(2):
        client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"completed": True})
        client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"completed": False})
    client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"completed": True})
    roll_recurring_tasks(db)
    dates = sorted(d for d in db.scalars(select(Task.due_date)).all() if d)
    assert dates == [today, today + timedelta(days=1)]


def test_workflow7_export_validate_restore(client: TestClient) -> None:
    h = _signup_and_login(client)
    client.post("/api/v1/tasks", headers=h, json={"title": "Exported task"})
    client.post("/api/v1/notes", headers=h, json={"title": "Exported note"})
    backup = client.get("/api/v1/data/backup", headers=h).content
    client.cookies.clear()
    r = client.post(
        "/api/v1/auth/register", json={"email": "restore@example.com", "password": "Restore123", "full_name": "R"}
    )
    h2 = auth_header(r.json()["access_token"])
    prev = client.post(
        "/api/v1/data/restore/preview", headers=h2, files={"file": ("b.json", io.BytesIO(backup))}
    ).json()
    assert {d["name"]: d["rows"] for d in prev["preview"]["datasets"]}["tasks"] == 1
    res = client.post(
        f"/api/v1/data/restore/{prev['job_id']}/confirm", headers=h2, json={"strategy": "skip_existing"}
    ).json()
    assert res["datasets"]["tasks"]["inserted"] == 1 and res["datasets"]["notes"]["inserted"] == 1
    assert (
        client.get("/api/v1/tasks", headers=h2, params={"view": "all"}).json()["items"][0]["title"] == "Exported task"
    )
