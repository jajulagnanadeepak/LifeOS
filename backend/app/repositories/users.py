import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User, UserPreferences, UserSettings


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower()))

    def create(self, *, email: str, password_hash: str, full_name: str, timezone: str) -> User:
        user = User(email=email.lower(), password_hash=password_hash, full_name=full_name)
        user.preferences = UserPreferences(timezone=timezone)
        user.settings = UserSettings()
        self.db.add(user)
        self.db.flush()
        return user
