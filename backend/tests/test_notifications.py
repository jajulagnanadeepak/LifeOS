"""Notification service: dedupe, preferences, scanners, email delivery and the center API."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Notification, NotificationDelivery, Task, User
from app.services.notifications import notify, send_pending_emails
from app.services.reminder_scanner import scan_deadlines, scan_due_reminders, scan_task_reminders
from tests.conftest import FakeEmail, auth_header, register


def _uid(db: Session) -> uuid.UUID:
    return db.scalars(select(User.id)).one()


def test_notify_dedupes_and_respects_preferences(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    uid = _uid(db)
    assert notify(db, uid, "task", "One", dedupe_key="k1") is not None
    assert notify(db, uid, "task", "One again", dedupe_key="k1") is None
    db.commit()
    client.patch("/api/v1/users/me/settings", headers=h, json={"notify_tasks": False})
    db.expire_all()
    assert notify(db, uid, "task", "Muted", dedupe_key="k2") is None
    assert notify(db, uid, "system", "Always", dedupe_key="k3") is not None
    db.commit()
    assert db.scalar(select(func.count()).select_from(Notification)) == 2


def test_task_reminder_and_deadline_scanners_are_idempotent(client: TestClient, db: Session) -> None:
    h = auth_header(register(client, timezone="Asia/Kolkata")["access_token"])
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    from zoneinfo import ZoneInfo

    tomorrow = (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=1)).date()
    t = client.post(
        "/api/v1/tasks", headers=h, json={"title": "Call bank", "remind_at": past, "due_date": tomorrow.isoformat()}
    ).json()
    client.post("/api/v1/tasks", headers=h, json={"title": "Done already", "remind_at": past, "status": "completed"})
    assert scan_task_reminders(db) == 1
    assert scan_task_reminders(db) == 0
    assert scan_deadlines(db) == 1
    assert scan_deadlines(db) == 0
    titles = sorted(db.scalars(select(Notification.title)).all())
    assert titles == ["Call bank", "Due tomorrow: Call bank"]
    # Rescheduling the reminder makes it eligible again.
    client.patch(
        f"/api/v1/tasks/{t['id']}",
        headers=h,
        json={"remind_at": (datetime.now(UTC) - timedelta(seconds=5)).isoformat()},
    )
    assert scan_task_reminders(db) == 1
    assert db.get(Task, uuid.UUID(t["id"])) is not None


def test_phase1_reminders_still_notify_once(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    client.post(
        "/api/v1/reminders",
        headers=h,
        json={"title": "Stretch", "remind_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()},
    )
    assert scan_due_reminders(db) == 1
    assert scan_due_reminders(db) == 0


def test_email_delivery_success_failure_and_history(client: TestClient, db: Session, fake_email: FakeEmail) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/settings", headers=h, json={"notify_email": True})
    uid = _uid(db)
    notify(db, uid, "system", "Hello by email", "Body text", dedupe_key="e1")
    db.commit()
    assert send_pending_emails(db) == 1
    assert fake_email.sent[0].subject == "LifeOS: Hello by email" and fake_email.sent[0].to == "ada@example.com"
    d = db.scalars(select(NotificationDelivery)).one()
    assert d.status == "sent" and d.sent_at is not None

    fake_email.fail = True
    notify(db, uid, "system", "Will fail", dedupe_key="e2")
    db.commit()
    for _ in range(3):
        assert send_pending_emails(db) == 0
    failed = db.scalars(select(NotificationDelivery).where(NotificationDelivery.status == "failed")).one()
    assert failed.attempts == 3 and "SMTP server unavailable" in (failed.error or "")
    hist = client.get("/api/v1/notifications/deliveries", headers=h).json()
    assert {x["status"] for x in hist["items"]} == {"sent", "failed"}
    assert client.get("/api/v1/notifications/channels", headers=h).json()["email_configured"] is True


def test_no_email_queued_without_smtp(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/settings", headers=h, json={"notify_email": True})
    notify(db, _uid(db), "system", "In-app only", dedupe_key="x")
    db.commit()
    assert db.scalar(select(func.count()).select_from(NotificationDelivery)) == 0
    assert client.get("/api/v1/notifications/channels", headers=h).json()["email_configured"] is False


def test_notification_center_actions(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    uid = _uid(db)
    for i in range(3):
        notify(db, uid, "system" if i else "task", f"N{i}", dedupe_key=f"n{i}")
    db.commit()
    items = client.get("/api/v1/notifications", headers=h).json()["items"]
    assert len(items) == 3
    assert client.get("/api/v1/notifications", headers=h, params={"kind": "task"}).json()["total"] == 1
    first = items[0]["id"]
    assert client.post(f"/api/v1/notifications/{first}/read", headers=h).json()["read_at"] is not None
    assert client.post(f"/api/v1/notifications/{first}/unread", headers=h).json()["read_at"] is None
    assert client.delete(f"/api/v1/notifications/{first}", headers=h).status_code == 204
    client.post("/api/v1/notifications/read-all", headers=h)
    assert client.get("/api/v1/notifications/unread-count", headers=h).json() == {"count": 0}
    assert "Deleted 2" in client.delete("/api/v1/notifications/read", headers=h).json()["message"]
    assert client.get("/api/v1/notifications", headers=h).json()["total"] == 0
