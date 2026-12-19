import re

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.user import UserRead, validate_timezone

PASSWORD_RULE = "at least 8 characters, including a letter and a number"


def _check_password(v: str) -> str:
    if len(v) < 8 or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError(f"Password must be {PASSWORD_RULE}")
    return v


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)

    _pw = field_validator("password")(_check_password)

    @field_validator("timezone")
    @classmethod
    def tz(cls, v: str | None) -> str | None:
        return None if v is None else validate_timezone(v)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)

    _pw = field_validator("new_password")(_check_password)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(max_length=128)

    _pw = field_validator("new_password")(_check_password)
