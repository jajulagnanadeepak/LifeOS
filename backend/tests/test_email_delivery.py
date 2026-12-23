"""Email delivery through the real SmtpEmailSender (no fakes): a local SMTP server for the
success path and a refused port for the failure path. No external email is sent."""

import socket
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from email import message_from_bytes
from typing import Any

import pytest
from aiosmtpd.controller import Controller
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import NotificationDelivery
from app.services.notifications import send_pending_emails
from app.services.reminder_scanner import scan_due_reminders, scan_task_reminders
from tests.conftest import auth_header, register


class Inbox:
    def __init__(self) -> None:
        self.messages: list[Any] = []

    async def handle_DATA(self, server: Any, session: Any, envelope: Any) -> str:  # noqa: N802
        self.messages.append(envelope)
        return "250 OK"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def smtp() -> Iterator[Inbox]:
    inbox = Inbox()
    port = free_port()
    controller = Controller(inbox, hostname="127.0.0.1", port=port)
    controller.start()
    s = get_settings()
    old = (s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_ssl)
    s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_ssl = (
        "127.0.0.1",
        port,
        "LifeOS <lifeos@localhost>",
        False,
        False,
    )
    yield inbox
    s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_ssl = old
    controller.stop()


def test_reminders_are_emailed_through_smtp_once(client: TestClient, db: Session, smtp: Inbox) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/settings", headers=h, json={"notify_email": True})
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    client.post(
        "/api/v1/reminders",
        headers=h,
        json={"title": "Call the bank", "notes": "Ask about the card", "remind_at": past},
    )
    client.post("/api/v1/tasks", headers=h, json={"title": "Submit timesheet", "remind_at": past})
    assert scan_due_reminders(db) == 1 and scan_task_reminders(db) == 1
    assert send_pending_emails(db) == 2
    assert send_pending_emails(db) == 0  # nothing re-sent
    assert scan_due_reminders(db) == 0  # and no duplicate notifications on the next scan
    assert len(smtp.messages) == 2
    subjects = sorted(message_from_bytes(m.content)["Subject"] for m in smtp.messages)
    assert subjects == ["LifeOS: Call the bank", "LifeOS: Submit timesheet"]
    assert all(m.rcpt_tos == ["ada@example.com"] for m in smtp.messages)
    body = next(message_from_bytes(m.content) for m in smtp.messages if b"Call the bank" in m.content).get_payload()
    assert "Ask about the card" in body and "email notifications are on" in body
    statuses = {d.status for d in db.scalars(select(NotificationDelivery)).all()}
    assert statuses == {"sent"}


def test_password_reset_email_is_delivered(client: TestClient, smtp: Inbox) -> None:
    register(client)
    r = client.post("/api/v1/auth/password-reset/request", json={"email": "ada@example.com"})
    assert r.status_code == 202
    assert len(smtp.messages) == 1
    msg = message_from_bytes(smtp.messages[0].content)
    assert msg["Subject"] == "Reset your LifeOS password" and "/reset-password?token=" in msg.get_payload()
    # Unknown addresses get the same response and no email.
    client.post("/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"})
    assert len(smtp.messages) == 1


def test_unreachable_smtp_server_is_recorded_and_retried(client: TestClient, db: Session) -> None:
    s = get_settings()
    old = (s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_timeout_seconds)
    s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_timeout_seconds = (
        "127.0.0.1",
        free_port(),
        "lifeos@localhost",
        False,
        2.0,
    )
    try:
        h = auth_header(register(client)["access_token"])
        client.patch("/api/v1/users/me/settings", headers=h, json={"notify_email": True})
        client.post(
            "/api/v1/reminders",
            headers=h,
            json={"title": "x", "remind_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()},
        )
        scan_due_reminders(db)
        for attempt in (1, 2, 3):
            assert send_pending_emails(db) == 0
            d = db.scalars(select(NotificationDelivery)).one()
            db.refresh(d)
            assert d.attempts == attempt and any(e in (d.error or "") for e in ("Connection", "Timeout", "refused"))
        assert d.status == "failed"
        assert send_pending_emails(db) == 0  # given up after 3 attempts
        db.refresh(d)
        assert d.attempts == 3
        # The in-app notification still exists.
        assert client.get("/api/v1/notifications/unread-count", headers=h).json()["count"] == 1
    finally:
        s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_timeout_seconds = old


def test_outage_does_not_stall_the_scheduler(client: TestClient, db: Session) -> None:
    """With the SMTP server down, one tick attempts one email instead of waiting on each."""
    s = get_settings()
    old = (s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_timeout_seconds)
    s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_timeout_seconds = (
        "127.0.0.1",
        free_port(),
        "lifeos@localhost",
        False,
        1.0,
    )
    try:
        h = auth_header(register(client)["access_token"])
        client.patch("/api/v1/users/me/settings", headers=h, json={"notify_email": True})
        past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
        for i in range(5):
            client.post("/api/v1/reminders", headers=h, json={"title": f"r{i}", "remind_at": past})
        scan_due_reminders(db)
        send_pending_emails(db)
        attempts = sorted(d.attempts for d in db.scalars(select(NotificationDelivery)).all())
        assert attempts == [0, 0, 0, 0, 1]
    finally:
        s.smtp_host, s.smtp_port, s.smtp_from, s.smtp_starttls, s.smtp_timeout_seconds = old
