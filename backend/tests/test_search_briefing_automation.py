"""Universal search, daily briefing, weekly review, automations and the scheduler."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Automation, AutomationRun, Notification, Task
from app.services import automation_service, briefing_service
from app.services.scheduler import run_tick
from tests.conftest import auth_header, register, two_users


def test_universal_search_covers_modules_and_is_isolated(client: TestClient) -> None:
    a, b = two_users(client)
    client.post("/api/v1/tasks", headers=a, json={"title": "Prepare kubernetes demo"})
    client.post("/api/v1/projects", headers=a, json={"name": "Kubernetes migration"})
    client.post(
        "/api/v1/events",
        headers=a,
        json={"title": "Kubernetes meetup", "start_at": "2027-02-01T18:00:00Z", "end_at": "2027-02-01T20:00:00Z"},
    )
    client.post("/api/v1/bookmarks", headers=a, json={"url": "https://kubernetes.io", "title": "K8s docs"})
    client.post("/api/v1/learning/skills", headers=a, json={"name": "Kubernetes"})
    client.post("/api/v1/career/applications", headers=a, json={"company": "Kubeco", "role": "SRE"})
    client.post(
        "/api/v1/finance/transactions",
        headers=a,
        json={"description": "Kubernetes course", "amount": "30", "category": "education"},
    )
    res = client.get("/api/v1/search", headers=a, params={"q": "kubernetes", "limit": 5}).json()
    types = {g["type"] for g in res["groups"]}
    assert {"task", "project", "event", "bookmark", "skill", "expense"} <= types
    assert any(h["url"].startswith("/calendar?event=") for g in res["groups"] for h in g["items"])
    # Partial words match via substring; filters restrict types.
    partial = client.get("/api/v1/search", headers=a, params={"q": "kube", "types": ["application"]}).json()
    assert partial["groups"][0]["items"][0]["title"] == "SRE · Kubeco"
    assert client.get("/api/v1/search", headers=b, params={"q": "kubernetes"}).json()["total"] == 0


def test_semantic_search_when_allowed(client: TestClient, fake_ai: object) -> None:
    from app.db.session import SessionLocal
    from app.services.knowledge_service import embed_pending_chunks

    h = auth_header(register(client)["access_token"])
    client.post("/api/v1/notes", headers=h, json={"title": "Holiday", "content": "beach vacation in goa sunshine"})
    client.patch("/api/v1/users/me/settings", headers=h, json={"privacy_ai_use_personal_data": True})
    with SessionLocal() as s:
        assert embed_pending_chunks(s) == 1
    res = client.get(
        "/api/v1/search", headers=h, params={"q": "sunshine goa trip", "semantic": True, "types": ["note"]}
    ).json()
    assert res["semantic_used"] is True


def test_daily_briefing_dismiss_and_weekly_review(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    today = datetime.now(UTC).date()
    client.post("/api/v1/tasks", headers=h, json={"title": "Due today", "due_date": today.isoformat()})
    client.post("/api/v1/tasks", headers=h, json={"title": "Late", "due_date": (today - timedelta(days=2)).isoformat()})
    imp = client.post("/api/v1/tasks", headers=h, json={"title": "Big rock", "priority": "high"}).json()
    client.post("/api/v1/tasks", headers=h, json={"title": "Soon", "due_date": (today + timedelta(days=3)).isoformat()})
    now = datetime.now(UTC)
    client.post(
        "/api/v1/events",
        headers=h,
        json={"title": "Now-ish", "start_at": now.isoformat(), "end_at": (now + timedelta(minutes=30)).isoformat()},
    )
    client.post(
        "/api/v1/finance/subscriptions",
        headers=h,
        json={"name": "Gym", "amount": "30", "next_payment_date": (today + timedelta(days=4)).isoformat()},
    )
    b = client.get("/api/v1/briefing/daily", headers=h).json()
    assert [t["title"] for t in b["due_today"]] == ["Due today"] and [t["title"] for t in b["overdue_tasks"]] == [
        "Late"
    ]
    assert [t["title"] for t in b["important_tasks"]] == ["Big rock"]
    assert {d["type"] for d in b["upcoming_deadlines"]} == {"task", "subscription"}
    assert b["events"][0]["title"] == "Now-ish"
    assert client.post("/api/v1/briefing/dismiss", headers=h, json={"item_key": f"task:{imp['id']}"}).status_code == 204
    assert client.get("/api/v1/briefing/daily", headers=h).json()["important_tasks"] == []
    assert client.post("/api/v1/briefing/dismiss", headers=h, json={"item_key": "drop table"}).status_code == 422

    t = client.post("/api/v1/tasks", headers=h, json={"title": "Finished"}).json()
    client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"completed": True})
    client.post(
        "/api/v1/finance/transactions", headers=h, json={"description": "Coffee", "amount": "4", "category": "food"}
    )
    w = client.get("/api/v1/briefing/weekly", headers=h).json()
    assert w["tasks_completed"] == 1 and w["tasks_completed_list"][0]["title"] == "Finished"
    assert w["expenses"]["expense"] == "4.00" and w["tasks_created"] == 5


def test_scheduled_briefing_notification_once(client: TestClient, db: Session, monkeypatch: object) -> None:
    h = auth_header(register(client)["access_token"])
    hhmm = (datetime.now(UTC) - timedelta(minutes=5)).strftime("%H:%M")
    client.patch("/api/v1/users/me/settings", headers=h, json={"briefing_daily_enabled": True, "briefing_time": hhmm})
    assert briefing_service.scan_briefings(db) == 1
    assert briefing_service.scan_briefings(db) == 0
    assert db.scalars(select(Notification.title)).one() == "Your daily briefing"


def test_schedule_automation_runs_once_per_slot(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    r = client.post(
        "/api/v1/automations",
        headers=h,
        json={
            "name": "Sunday review",
            "trigger_type": "schedule",
            "trigger_config": {"freq": "weekly", "weekdays": [6], "time": "18:00"},
            "action_type": "create_notification",
            "action_config": {"title": "Review your week ({date})"},
        },
    )
    assert r.status_code == 201, r.text
    auto = r.json()
    nxt = datetime.fromisoformat(auto["next_run_at"])
    assert nxt > datetime.now(UTC) and nxt.weekday() in (6, 0)  # Sunday 18:00 UTC
    # Make it due, then run the job twice.
    row = db.get(Automation, __import__("uuid").UUID(auto["id"]))
    assert row is not None
    row.next_run_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert automation_service.run_due_automations(db) == 1
    db.expire_all()
    assert automation_service.run_due_automations(db) == 0
    note = db.scalars(select(Notification)).one()
    assert note.title.startswith("Review your week (") and "{date}" not in note.title
    runs = client.get(f"/api/v1/automations/{auto['id']}/runs", headers=h).json()
    assert runs["total"] == 1 and runs["items"][0]["status"] == "success"
    assert client.get(f"/api/v1/automations/{auto['id']}", headers=h).json()["next_run_at"] > auto["next_run_at"][:10]


def test_due_date_automation_and_manual_run(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    client.post("/api/v1/tasks", headers=h, json={"title": "Submit form", "due_date": tomorrow})
    auto = client.post(
        "/api/v1/automations",
        headers=h,
        json={
            "name": "Deadline nudge",
            "trigger_type": "task_due",
            "trigger_config": {"days_before": 1},
            "action_type": "create_notification",
            "action_config": {"title": "{task_title} is due {due_date}"},
        },
    ).json()
    assert automation_service.run_due_automations(db) == 1
    assert automation_service.run_due_automations(db) == 0
    assert db.scalars(select(Notification.title)).one() == f"Submit form is due {tomorrow}"

    gen = client.post(
        "/api/v1/automations",
        headers=h,
        json={
            "name": "Make task",
            "trigger_type": "manual",
            "action_type": "create_task",
            "action_config": {"title": "Weekly planning", "due_in_days": 1},
        },
    ).json()
    run = client.post(f"/api/v1/automations/{gen['id']}/run", headers=h).json()
    assert run["status"] == "success" and "Weekly planning" in run["message"]
    assert db.scalar(select(func.count()).select_from(Task).where(Task.title == "Weekly planning")) == 1
    # Disable stops scheduled execution; invalid configs are rejected.
    assert (
        client.patch(f"/api/v1/automations/{auto['id']}", headers=h, json={"enabled": False}).json()["enabled"] is False
    )
    bad = client.post(
        "/api/v1/automations",
        headers=h,
        json={"name": "x", "trigger_type": "task_due", "action_type": "generate_summary", "action_config": {}},
    )
    assert bad.status_code == 422
    bad2 = client.post(
        "/api/v1/automations",
        headers=h,
        json={
            "name": "x",
            "trigger_type": "schedule",
            "trigger_config": {"time": "25:00"},
            "action_type": "create_notification",
            "action_config": {"title": "t"},
        },
    )
    assert bad2.status_code == 422
    summary = client.post(
        "/api/v1/automations",
        headers=h,
        json={
            "name": "Brief",
            "trigger_type": "manual",
            "action_type": "generate_summary",
            "action_config": {"kind": "learning_summary"},
        },
    ).json()
    assert "Learning summary" in client.post(f"/api/v1/automations/{summary['id']}/run", headers=h).json()["message"]
    assert db.scalar(select(func.count()).select_from(AutomationRun)) == 3


def test_scheduler_tick_runs_every_job(client: TestClient, db: Session) -> None:
    register(client)
    results = run_tick(db)
    assert set(results) >= {"reminders", "automations", "emails", "documents", "embeddings", "briefings"}
    assert all(v >= 0 for v in results.values()), results
