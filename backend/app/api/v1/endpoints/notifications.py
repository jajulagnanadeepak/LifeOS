import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import ColumnElement, delete, func, select, update

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Notification, NotificationDelivery
from app.repositories.owned import OwnedRepository
from app.schemas.common import Message, ORMModel, Page
from app.schemas.records import NotificationRead
from app.services.email import get_email_sender
from app.utils.pagination import PageParams, page_params
from app.utils.time import utcnow

router = APIRouter(prefix="/notifications", tags=["notifications"])


class DeliveryRead(ORMModel):
    id: uuid.UUID
    notification_id: uuid.UUID
    channel: str
    status: str
    attempts: int
    error: str | None
    sent_at: datetime | None
    created_at: datetime


@router.get("", response_model=Page[NotificationRead])
def list_notifications(
    db: DbSession,
    user: CurrentUser,
    page: Annotated[PageParams, Depends(page_params)],
    unread_only: bool = Query(default=False),
    kind: str | None = Query(default=None, max_length=40),
) -> Page[NotificationRead]:
    repo = OwnedRepository(db, Notification, user.id)
    filters: list[ColumnElement[bool]] = [Notification.read_at.is_(None)] if unread_only else []
    if kind:
        filters.append(Notification.kind == kind)
    items, total = repo.list(
        filters=filters, order_by=[Notification.created_at.desc()], limit=page.limit, offset=page.offset
    )
    return Page(
        items=[NotificationRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )


@router.get("/unread-count")
def unread_count(db: DbSession, user: CurrentUser) -> dict[str, int]:
    n = db.scalar(select(func.count()).where(Notification.user_id == user.id, Notification.read_at.is_(None)))
    return {"count": n or 0}


@router.get("/deliveries", response_model=Page[DeliveryRead])
def deliveries(
    db: DbSession, user: CurrentUser, page: Annotated[PageParams, Depends(page_params)]
) -> Page[DeliveryRead]:
    """Email delivery history (status and errors)."""
    items, total = OwnedRepository(db, NotificationDelivery, user.id).list(
        order_by=[NotificationDelivery.created_at.desc()], limit=page.limit, offset=page.offset
    )
    return Page(
        items=[DeliveryRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )


@router.get("/channels")
def channels(user: CurrentUser) -> dict[str, object]:
    return {
        "in_app": True,
        "email_configured": get_email_sender().is_configured(),
        "email_enabled": user.settings.notify_email,
    }


@router.post("/{notification_id}/read", response_model=NotificationRead)
def mark_read(notification_id: uuid.UUID, db: DbSession, user: CurrentUser) -> NotificationRead:
    repo = OwnedRepository(db, Notification, user.id)
    n = repo.get(notification_id)
    if n is None:
        raise NotFoundError("Notification not found")
    return NotificationRead.model_validate(repo.update(n, {"read_at": n.read_at or utcnow()}))


@router.post("/{notification_id}/unread", response_model=NotificationRead)
def mark_unread(notification_id: uuid.UUID, db: DbSession, user: CurrentUser) -> NotificationRead:
    repo = OwnedRepository(db, Notification, user.id)
    n = repo.get(notification_id)
    if n is None:
        raise NotFoundError("Notification not found")
    return NotificationRead.model_validate(repo.update(n, {"read_at": None}))


@router.post("/read-all", response_model=Message)
def mark_all_read(db: DbSession, user: CurrentUser) -> Message:
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()
    return Message(message="All notifications marked as read")


@router.delete("/read", response_model=Message)
def delete_read(db: DbSession, user: CurrentUser) -> Message:
    res = db.execute(delete(Notification).where(Notification.user_id == user.id, Notification.read_at.is_not(None)))
    db.commit()
    return Message(message=f"Deleted {res.rowcount} read notifications")  # type: ignore[attr-defined]


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(notification_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    repo = OwnedRepository(db, Notification, user.id)
    n = repo.get(notification_id)
    if n is None:
        raise NotFoundError("Notification not found")
    repo.delete(n)
