"""Central notification service.

`notify()` is the only way the app creates notifications. It respects the user's per-type
preferences and, with a `dedupe_key`, is idempotent: the unique index on
(user_id, dedupe_key) means a job that runs twice never notifies twice.
"""

import smtplib
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import Notification, NotificationDelivery, User, UserSettings
from app.services.email import OutgoingEmail, get_email_sender
from app.utils.time import utcnow

log = get_logger(__name__)

# Notification kind -> the UserSettings switch that controls it.
KIND_SETTING: dict[str, str] = {
    "reminder": "notify_reminders",
    "task": "notify_tasks",
    "deadline": "notify_deadlines",
    "event": "notify_events",
    "subscription": "notify_subscriptions",
    "budget": "notify_budget",
    "study": "notify_study",
    "career": "notify_career",
    "automation": "notify_automations",
}

MAX_EMAIL_ATTEMPTS = 3


def kind_enabled(settings: UserSettings | None, kind: str) -> bool:
    if settings is None:
        return True
    attr = KIND_SETTING.get(kind)
    return True if attr is None else bool(getattr(settings, attr))


def notify(
    db: Session,
    user_id: uuid.UUID,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    dedupe_key: str | None = None,
) -> uuid.UUID | None:
    """Adds a notification to the current transaction (caller commits). Returns its id,
    or None when the user turned this kind off or the dedupe key was already used."""
    settings = db.get(UserSettings, user_id)
    if not kind_enabled(settings, kind):
        return None
    in_app = settings is None or settings.notify_in_app
    email = settings is not None and settings.notify_email and get_email_sender().is_configured()
    if not in_app and not email:
        return None
    values = {
        "id": uuid.uuid4(),
        "user_id": user_id,
        "kind": kind,
        "title": title[:200],
        "body": body,
        "link": link,
        "dedupe_key": dedupe_key,
        # Email-only users still get a row for delivery history; it starts as read.
        "read_at": None if in_app else utcnow(),
    }
    stmt = insert(Notification).values(**values).on_conflict_do_nothing().returning(Notification.id)
    new_id = db.scalar(stmt)
    if new_id is None:
        return None
    if email:
        db.add(NotificationDelivery(notification_id=new_id, user_id=user_id, channel="email", status="pending"))
    return new_id


def send_pending_emails(db: Session, limit: int = 50) -> int:
    """Delivers queued emails. Failures are recorded and retried up to MAX_EMAIL_ATTEMPTS."""
    sender = get_email_sender()
    if not sender.is_configured():
        return 0
    rows = db.scalars(
        select(NotificationDelivery)
        .where(NotificationDelivery.status == "pending", NotificationDelivery.channel == "email")
        .order_by(NotificationDelivery.created_at)
        .with_for_update(skip_locked=True)
        .limit(limit)
    ).all()
    sent = 0
    for d in rows:
        notification = db.get(Notification, d.notification_id)
        user = db.get(User, d.user_id)
        if notification is None or user is None:
            d.status = "failed"
            d.error = "Notification or user no longer exists"
            continue
        d.attempts += 1
        try:
            text = notification.body or ""
            sender.send(
                OutgoingEmail(
                    to=user.email,
                    subject=f"LifeOS: {notification.title}",
                    text=f"{notification.title}\n\n{text}\n\nYou receive this because email notifications are on in "
                    "LifeOS Settings > Notifications.",
                )
            )
            d.status = "sent"
            d.sent_at = utcnow()
            d.error = None
            sent += 1
        except Exception as exc:  # noqa: BLE001 - any transport error is recorded
            d.error = f"{type(exc).__name__}: {exc}"[:300]
            if d.attempts >= MAX_EMAIL_ATTEMPTS:
                d.status = "failed"
            log.warning("email_delivery_failed", delivery_id=str(d.id), attempts=d.attempts)
            if isinstance(exc, (OSError, smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError)):
                # The server is unreachable: don't wait out a timeout for every queued email.
                # The remaining deliveries are retried on the next scheduler tick.
                break
    db.commit()
    return sent
