"""Registration, login, refresh-token rotation and password management."""

import uuid
from datetime import timedelta

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, AuthenticationError, ConflictError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.models import PasswordResetToken, RefreshToken, User
from app.repositories.users import UserRepository
from app.schemas.auth import RegisterRequest
from app.services import audit
from app.utils.time import utcnow

log = get_logger(__name__)

# Verifying against a fixed hash when the email is unknown keeps timing similar.
_DUMMY_HASH = hash_password("dummy-password-for-timing-1")


class AuthResult:
    def __init__(self, user: User, access_token: str, expires_in: int, refresh_token: str) -> None:
        self.user = user
        self.access_token = access_token
        self.expires_in = expires_in
        self.refresh_token = refresh_token


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.settings = get_settings()

    # -- sessions ---------------------------------------------------------
    def _issue(self, user: User, request: Request | None, family_id: uuid.UUID | None = None) -> AuthResult:
        raw = generate_opaque_token()
        ip, ua = audit.client_info(request)
        self.db.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(raw),
                family_id=family_id or uuid.uuid4(),
                expires_at=utcnow() + timedelta(days=self.settings.refresh_token_expire_days),
                user_agent=ua,
                ip_address=ip,
            )
        )
        access, expires_in = create_access_token(user.id)
        return AuthResult(user, access, expires_in, raw)

    def register(self, data: RegisterRequest, request: Request | None) -> AuthResult:
        if self.users.get_by_email(data.email):
            raise ConflictError("An account with this email already exists")
        user = self.users.create(
            email=data.email,
            password_hash=hash_password(data.password),
            full_name=data.full_name,
            timezone=data.timezone or "UTC",
        )
        user.last_login_at = utcnow()
        result = self._issue(user, request)
        audit.record(self.db, "user.register", user_id=user.id, request=request)
        self.db.commit()
        return result

    def login(self, email: str, password: str, request: Request | None) -> AuthResult:
        user = self.users.get_by_email(email)
        if user is None:
            verify_password(password, _DUMMY_HASH)
            raise AuthenticationError("Incorrect email or password")
        if not verify_password(password, user.password_hash) or not user.is_active:
            audit.record(self.db, "auth.login_failed", user_id=user.id, request=request)
            self.db.commit()
            raise AuthenticationError("Incorrect email or password")
        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = utcnow()
        result = self._issue(user, request)
        audit.record(self.db, "auth.login", user_id=user.id, request=request)
        self.db.commit()
        return result

    def refresh(self, raw_token: str | None, request: Request | None) -> AuthResult:
        if not raw_token:
            raise AuthenticationError("Missing refresh token")
        record = self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        if record is None:
            raise AuthenticationError("Invalid refresh token")
        if record.revoked_at is not None:
            # Reuse of a rotated token: assume theft and revoke the whole family.
            self._revoke_family(record.family_id)
            audit.record(self.db, "auth.refresh_reuse_detected", user_id=record.user_id, request=request)
            self.db.commit()
            log.warning("refresh_token_reuse", user_id=str(record.user_id))
            raise AuthenticationError("Session expired, please sign in again")
        if record.expires_at <= utcnow():
            raise AuthenticationError("Session expired, please sign in again")
        user = self.users.get(record.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid refresh token")
        record.revoked_at = utcnow()
        result = self._issue(user, request, family_id=record.family_id)
        self.db.commit()
        return result

    def logout(self, raw_token: str | None, request: Request | None) -> None:
        if not raw_token:
            return
        record = self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        if record is None:
            return
        self._revoke_family(record.family_id)
        audit.record(self.db, "auth.logout", user_id=record.user_id, request=request)
        self.db.commit()

    def _revoke_family(self, family_id: uuid.UUID) -> None:
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )

    def revoke_all_sessions(self, user_id: uuid.UUID, except_family: uuid.UUID | None = None) -> None:
        stmt = update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        if except_family is not None:
            stmt = stmt.where(RefreshToken.family_id != except_family)
        self.db.execute(stmt.values(revoked_at=utcnow()))

    def current_family(self, raw_token: str | None) -> uuid.UUID | None:
        if not raw_token:
            return None
        record = self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        return record.family_id if record else None

    # -- passwords --------------------------------------------------------
    def change_password(
        self, user: User, current: str, new: str, request: Request | None, raw_refresh: str | None
    ) -> None:
        if not verify_password(current, user.password_hash):
            raise AppError("Current password is incorrect")
        if current == new:
            raise AppError("New password must be different from the current password")
        user.password_hash = hash_password(new)
        user.password_changed_at = utcnow()
        # Sign out every other device; keep the current session.
        self.revoke_all_sessions(user.id, except_family=self.current_family(raw_refresh))
        audit.record(self.db, "user.password_changed", user_id=user.id, request=request)
        self.db.commit()

    def request_password_reset(self, email: str, request: Request | None) -> str | None:
        """Creates a reset token. Returns the raw token so a mail sender can deliver it;
        no email transport exists in Phase 1, so in development it is only logged."""
        user = self.users.get_by_email(email)
        if user is None:
            return None
        raw = generate_opaque_token()
        self.db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw),
                expires_at=utcnow() + timedelta(minutes=self.settings.password_reset_expire_minutes),
            )
        )
        audit.record(self.db, "user.password_reset_requested", user_id=user.id, request=request)
        self.db.commit()
        from app.services.email import OutgoingEmail, get_email_sender

        sender = get_email_sender()
        if sender.is_configured():
            link = f"{self.settings.app_base_url.rstrip('/')}/reset-password?token={raw}"
            try:
                sender.send(
                    OutgoingEmail(
                        to=user.email,
                        subject="Reset your LifeOS password",
                        text=f"Use this link within {self.settings.password_reset_expire_minutes} minutes to choose a new "
                        f"password:\n\n{link}\n\nIf you didn't ask for this, ignore this email.",
                    )
                )
            except Exception as exc:  # noqa: BLE001 - the response is identical either way
                log.warning("password_reset_email_failed", error=type(exc).__name__)
        elif not self.settings.is_production:
            log.info("password_reset_token_dev_only", email=user.email, token=raw)
        return raw

    def confirm_password_reset(self, raw_token: str, new_password: str, request: Request | None) -> None:
        record = self.db.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token))
        )
        if record is None or record.used_at is not None or record.expires_at <= utcnow():
            raise AppError("This reset link is invalid or has expired")
        user = self.users.get(record.user_id)
        if user is None:
            raise AppError("This reset link is invalid or has expired")
        user.password_hash = hash_password(new_password)
        user.password_changed_at = utcnow()
        record.used_at = utcnow()
        self.revoke_all_sessions(user.id)
        audit.record(self.db, "user.password_reset", user_id=user.id, request=request)
        self.db.commit()
