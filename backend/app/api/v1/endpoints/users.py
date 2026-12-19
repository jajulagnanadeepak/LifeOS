from typing import Any

from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import verify_password
from app.schemas.user import (
    DeleteAccountRequest,
    PreferencesRead,
    PreferencesUpdate,
    SettingsRead,
    SettingsUpdate,
    UserRead,
    UserUpdate,
)
from app.services import audit
from app.services.export_service import export_user_data

router = APIRouter(prefix="/users/me", tags=["users"])
settings = get_settings()


@router.get("", response_model=UserRead)
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.patch("", response_model=UserRead)
def update_me(data: UserUpdate, user: CurrentUser, db: DbSession) -> UserRead:
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(user, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return UserRead.model_validate(user)


@router.get("/preferences", response_model=PreferencesRead)
def get_preferences(user: CurrentUser) -> PreferencesRead:
    return PreferencesRead.model_validate(user.preferences)


@router.patch("/preferences", response_model=PreferencesRead)
def update_preferences(data: PreferencesUpdate, user: CurrentUser, db: DbSession) -> PreferencesRead:
    for k, v in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(user.preferences, k, v)
    db.commit()
    return PreferencesRead.model_validate(user.preferences)


@router.get("/settings", response_model=SettingsRead)
def get_settings_(user: CurrentUser) -> SettingsRead:
    return SettingsRead.model_validate(user.settings)


@router.patch("/settings", response_model=SettingsRead)
def update_settings(data: SettingsUpdate, user: CurrentUser, db: DbSession) -> SettingsRead:
    from app.services import knowledge_service

    values = data.model_dump(exclude_unset=True, exclude_none=True)
    revoked = values.get("privacy_ai_use_personal_data") is False and user.settings.privacy_ai_use_personal_data
    for k, v in values.items():
        setattr(user.settings, k, v)
    if revoked:
        # Consent withdrawn: drop embeddings derived from the user's notes and documents.
        knowledge_service.clear_embeddings(db, user.id)
    if "privacy_ai_use_personal_data" in values:
        audit.record(
            db,
            "privacy.ai_consent_changed",
            user_id=user.id,
            metadata={"enabled": values["privacy_ai_use_personal_data"]},
        )
    db.commit()
    return SettingsRead.model_validate(user.settings)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    data: DeleteAccountRequest, request: Request, response: Response, user: CurrentUser, db: DbSession
) -> None:
    """Permanently deletes the account, every record and every stored file."""
    from app.core.logging import get_logger
    from app.services.documents_service import delete_all_user_files
    from app.services.storage import get_storage

    if not verify_password(data.password, user.password_hash):
        raise AppError("Password is incorrect")
    delete_all_user_files(db, user.id)
    from sqlalchemy import select

    from app.models import RestoreJob

    for key in db.scalars(select(RestoreJob.storage_key).where(RestoreJob.user_id == user.id)).all():
        get_storage().delete(key)
    get_logger(__name__).info("account_deleted", user_id=str(user.id))
    db.delete(user)
    db.commit()
    response.delete_cookie(settings.refresh_cookie_name, path=f"{settings.api_v1_prefix}/auth")


@router.get("/export")
def export_data(user: CurrentUser, db: DbSession, response: Response) -> dict[str, Any]:
    audit.record(db, "user.data_exported", user_id=user.id)
    db.commit()
    response.headers["Content-Disposition"] = 'attachment; filename="lifeos-export.json"'
    return export_user_data(db, user)
