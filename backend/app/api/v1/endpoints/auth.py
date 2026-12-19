import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.core.rate_limit import rate_limit
from app.core.security import hash_token
from app.models import RefreshToken
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.common import Message
from app.schemas.user import SessionRead, UserRead
from app.services.auth_service import AuthResult, AuthService

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
RefreshCookie = Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)]


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_expire_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path=f"{settings.api_v1_prefix}/auth",
    )


def _token_response(response: Response, result: AuthResult) -> TokenResponse:
    _set_refresh_cookie(response, result.refresh_token)
    return TokenResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
        user=UserRead.model_validate(result.user),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register", 10, 3600))],
)
def register(data: RegisterRequest, request: Request, response: Response, db: DbSession) -> TokenResponse:
    return _token_response(response, AuthService(db).register(data, request))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit("login", 10, 60))])
def login(data: LoginRequest, request: Request, response: Response, db: DbSession) -> TokenResponse:
    return _token_response(response, AuthService(db).login(data.email, data.password, request))


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(rate_limit("refresh", 60, 60))])
def refresh(request: Request, response: Response, db: DbSession, token: RefreshCookie = None) -> TokenResponse:
    return _token_response(response, AuthService(db).refresh(token, request))


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: DbSession, token: RefreshCookie = None) -> Message:
    AuthService(db).logout(token, request)
    response.delete_cookie(settings.refresh_cookie_name, path=f"{settings.api_v1_prefix}/auth")
    return Message(message="Signed out")


@router.post("/change-password", response_model=Message)
def change_password(
    data: ChangePasswordRequest, request: Request, user: CurrentUser, db: DbSession, token: RefreshCookie = None
) -> Message:
    AuthService(db).change_password(user, data.current_password, data.new_password, request, token)
    return Message(message="Password updated. Other devices have been signed out.")


@router.post(
    "/password-reset/request",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("reset", 5, 900))],
)
def request_reset(data: PasswordResetRequest, request: Request, db: DbSession) -> Message:
    AuthService(db).request_password_reset(data.email, request)
    # Same response whether or not the account exists.
    return Message(message="If an account exists for that email, a reset link has been sent.")


@router.post(
    "/password-reset/confirm", response_model=Message, dependencies=[Depends(rate_limit("reset-confirm", 10, 900))]
)
def confirm_reset(data: PasswordResetConfirm, request: Request, db: DbSession) -> Message:
    AuthService(db).confirm_password_reset(data.token, data.new_password, request)
    return Message(message="Password reset. Please sign in.")


@router.get("/sessions", response_model=list[SessionRead])
def list_sessions(user: CurrentUser, db: DbSession, token: RefreshCookie = None) -> list[SessionRead]:
    now = datetime.now(UTC)
    current_hash = hash_token(token) if token else None
    rows = db.scalars(
        select(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now)
        .order_by(RefreshToken.created_at.desc())
    ).all()
    return [SessionRead.model_validate(r).model_copy(update={"current": r.token_hash == current_hash}) for r in rows]


@router.delete("/sessions/{session_id}", response_model=Message)
def revoke_session(session_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Message:
    row = db.scalar(select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.id == session_id))
    if row is None:
        raise NotFoundError("Session not found")
    row.revoked_at = datetime.now(UTC)
    db.commit()
    return Message(message="Session revoked")
