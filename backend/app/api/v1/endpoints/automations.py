import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import ValidationError
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, NotFoundError
from app.models import Automation, AutomationRun
from app.repositories.owned import OwnedRepository
from app.schemas.automation import (
    AutomationCreate,
    AutomationRead,
    AutomationRunRead,
    AutomationUpdate,
    _validate_configs,
)
from app.schemas.common import Page
from app.services import automation_service
from app.utils.pagination import PageParams, page_params

router = APIRouter(prefix="/automations", tags=["automations"])


def _get(db: DbSession, user: CurrentUser, automation_id: uuid.UUID) -> Automation:
    a = OwnedRepository(db, Automation, user.id).get(automation_id)
    if a is None:
        raise NotFoundError("Automation not found")
    return a


@router.get("", response_model=list[AutomationRead])
def list_automations(db: DbSession, user: CurrentUser) -> list[AutomationRead]:
    rows = db.scalars(
        select(Automation).where(Automation.user_id == user.id).order_by(Automation.created_at.desc()).limit(200)
    ).all()
    return [AutomationRead.model_validate(r) for r in rows]


@router.post("", response_model=AutomationRead, status_code=status.HTTP_201_CREATED)
def create_automation(data: AutomationCreate, db: DbSession, user: CurrentUser) -> AutomationRead:
    a = Automation(user_id=user.id, **data.model_dump())
    automation_service.refresh_next_run(a, user)
    db.add(a)
    db.commit()
    db.refresh(a)
    return AutomationRead.model_validate(a)


@router.get("/{automation_id}", response_model=AutomationRead)
def get_automation(automation_id: uuid.UUID, db: DbSession, user: CurrentUser) -> AutomationRead:
    return AutomationRead.model_validate(_get(db, user, automation_id))


@router.patch("/{automation_id}", response_model=AutomationRead)
def update_automation(
    automation_id: uuid.UUID, data: AutomationUpdate, db: DbSession, user: CurrentUser
) -> AutomationRead:
    a = _get(db, user, automation_id)
    values = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None or k == "description"}
    trigger = values.get("trigger_type", a.trigger_type)
    action = values.get("action_type", a.action_type)
    try:
        tcfg, acfg = _validate_configs(
            trigger,
            values.get("trigger_config", a.trigger_config),
            action,
            values.get("action_config", a.action_config),
        )
    except (ValidationError, ValueError) as exc:
        raise AppError(f"Invalid automation settings: {exc}") from None
    values.update(trigger_config=tcfg, action_config=acfg)
    for k, v in values.items():
        setattr(a, k, v)
    automation_service.refresh_next_run(a, user)
    db.commit()
    db.refresh(a)
    return AutomationRead.model_validate(a)


@router.delete("/{automation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_automation(automation_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    OwnedRepository(db, Automation, user.id).delete(_get(db, user, automation_id))


@router.post("/{automation_id}/run", response_model=AutomationRunRead)
def run_now(automation_id: uuid.UUID, db: DbSession, user: CurrentUser) -> AutomationRunRead:
    """User-requested run (works for any trigger type)."""
    a = _get(db, user, automation_id)
    values = {
        "task_title": "(example task)",
        "subscription_name": "(example subscription)",
        "due_date": "",
        "amount": "",
        "days": "",
    }
    run = automation_service.run_once(
        db,
        a,
        user,
        f"manual:{uuid.uuid4().hex}",
        values if a.trigger_type in ("task_due", "subscription_due") else None,
    )
    assert run is not None
    return AutomationRunRead.model_validate(run)


@router.get("/{automation_id}/runs", response_model=Page[AutomationRunRead])
def runs(
    automation_id: uuid.UUID, db: DbSession, user: CurrentUser, page: Annotated[PageParams, Depends(page_params)]
) -> Page[AutomationRunRead]:
    a = _get(db, user, automation_id)
    items, total = OwnedRepository(db, AutomationRun, user.id).list(
        filters=[AutomationRun.automation_id == a.id],
        order_by=[AutomationRun.created_at.desc()],
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[AutomationRunRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )
