import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


def client_info(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return ip, (ua[:300] if ua else None)


def record(
    db: Session,
    action: str,
    *,
    user_id: uuid.UUID | None,
    request: Request | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Adds an audit row to the current transaction (the caller commits)."""
    ip, ua = client_info(request)
    db.add(AuditLog(user_id=user_id, action=action, ip_address=ip, user_agent=ua, metadata_=metadata))
