"""Learning (skills, goals, study plans, sessions, practice) and career records."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.productivity import owner_column


def _fk(table: str, ondelete: str = "SET NULL") -> Mapped[uuid.UUID | None]:
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete=ondelete))


class Skill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "skills"
    __table_args__ = (
        CheckConstraint("current_level BETWEEN 0 AND 10 AND target_level BETWEEN 1 AND 10", name="levels"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str | None] = mapped_column(String(60))
    current_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    target_level: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    resources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class LearningGoal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "learning_goals"
    __table_args__ = (
        CheckConstraint("status IN ('active','paused','completed')", name="status"),
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    skill_id: Mapped[uuid.UUID | None] = _fk("skills")
    target_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudyPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "study_plans"
    __table_args__ = (CheckConstraint("status IN ('active','completed','archived')", name="status"),)

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    goal_id: Mapped[uuid.UUID | None] = _fk("learning_goals")
    skill_id: Mapped[uuid.UUID | None] = _fk("skills")
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)


class StudySession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "study_sessions"
    __table_args__ = (
        Index("ix_study_sessions_user_scheduled", "user_id", "scheduled_at"),
        Index("ix_study_sessions_user_completed", "user_id", "completed_at"),
        # Revisions of a session are created once per step (idempotent).
        Index("uq_study_sessions_revision", "revision_of_id", "revision_step", unique=True),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_id: Mapped[uuid.UUID | None] = _fk("study_plans", "CASCADE")
    skill_id: Mapped[uuid.UUID | None] = _fk("skills")
    goal_id: Mapped[uuid.UUID | None] = _fk("learning_goals")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    actual_minutes: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    is_revision: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revision_of_id: Mapped[uuid.UUID | None] = _fk("study_sessions", "CASCADE")
    revision_step: Mapped[int | None] = mapped_column(Integer)
    reminder_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PracticeRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "practice_records"
    __table_args__ = (
        Index("ix_practice_records_user_date", "user_id", "practiced_on"),
        CheckConstraint("difficulty IN ('easy','medium','hard')", name="difficulty"),
        CheckConstraint("status IN ('todo','attempted','solved','review')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(100))
    skill_id: Mapped[uuid.UUID | None] = _fk("skills")
    difficulty: Mapped[str] = mapped_column(String(6), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="solved", nullable=False)
    time_spent_minutes: Mapped[int | None] = mapped_column(Integer)
    url: Mapped[str | None] = mapped_column(String(2000))
    notes: Mapped[str | None] = mapped_column(Text)
    mistakes: Mapped[str | None] = mapped_column(Text)
    practiced_on: Mapped[date] = mapped_column(Date, nullable=False)


class Resume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resumes"

    user_id: Mapped[uuid.UUID] = owner_column()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(40), default="v1", nullable=False)
    target_role: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[uuid.UUID | None] = _fk("documents")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


APPLICATION_STATUSES = (
    "wishlist",
    "applied",
    "screening",
    "interviewing",
    "offer",
    "accepted",
    "rejected",
    "withdrawn",
)


class JobApplication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_applications"
    __table_args__ = (
        Index("ix_job_applications_user_status", "user_id", "status"),
        CheckConstraint(f"status IN ({','.join(repr(s) for s in APPLICATION_STATUSES)})", name="status"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200))
    job_url: Mapped[str | None] = mapped_column(String(2000))
    source: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(12), default="applied", nullable=False)
    applied_on: Mapped[date | None] = mapped_column(Date)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    salary: Mapped[str | None] = mapped_column(String(100))
    resume_id: Mapped[uuid.UUID | None] = _fk("resumes")
    notes: Mapped[str | None] = mapped_column(Text)


class Interview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interviews"
    __table_args__ = (
        Index("ix_interviews_user_scheduled", "user_id", "scheduled_at"),
        CheckConstraint("outcome IN ('pending','passed','failed','cancelled')", name="outcome"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    round: Mapped[str] = mapped_column(String(100), default="Interview", nullable=False)
    location: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(10), default="pending", nullable=False)


class InterviewQuestion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_questions"
    __table_args__ = (CheckConstraint("confidence BETWEEN 0 AND 5", name="confidence"),)

    user_id: Mapped[uuid.UUID] = owner_column()
    question: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str | None] = mapped_column(String(100))
    answer: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[str | None] = mapped_column(String(6))
    confidence: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    times_practiced: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_practiced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuestionPracticeLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "question_practice_logs"

    user_id: Mapped[uuid.UUID] = owner_column()
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confidence: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
