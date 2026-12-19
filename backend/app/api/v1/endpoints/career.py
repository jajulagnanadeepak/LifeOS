import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.crud import CrudSpec, build_crud_router, eq_filter
from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Document, Interview, InterviewQuestion, JobApplication, QuestionPracticeLog, Resume, User
from app.repositories.owned import OwnedRepository
from app.schemas.learning import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationUpdate,
    InterviewCreate,
    InterviewRead,
    InterviewUpdate,
    QuestionCreate,
    QuestionPractice,
    QuestionRead,
    QuestionUpdate,
    ResumeCreate,
    ResumeRead,
    ResumeUpdate,
)
from app.utils.time import local_today, utcnow

router = APIRouter(prefix="/career")


def _one_primary(db: Session, user: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if values.get("is_primary"):
        stmt = update(Resume).where(Resume.user_id == user.id).values(is_primary=False)
        if obj is not None:
            stmt = stmt.where(Resume.id != obj.id)
        db.execute(stmt)
    return values


def _applied_default(_: Session, user: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if obj is None and values.get("status") != "wishlist" and not values.get("applied_on"):
        values["applied_on"] = local_today(user.preferences.timezone)
    return values


specs = [
    CrudSpec(
        model=Resume,
        read=ResumeRead,
        create=ResumeCreate,
        update=ResumeUpdate,
        prefix="/resumes",
        label="Resume",
        tag="career",
        search_fields=("title", "target_role", "notes"),
        default_order=lambda: [Resume.is_primary.desc(), Resume.updated_at.desc()],
        owned_refs={"document_id": Document},
        before_save=_one_primary,
    ),
    CrudSpec(
        model=JobApplication,
        read=ApplicationRead,
        create=ApplicationCreate,
        update=ApplicationUpdate,
        prefix="/applications",
        label="Application",
        tag="career",
        search_fields=("company", "role", "notes", "location"),
        default_order=lambda: [JobApplication.updated_at.desc()],
        sort_options={
            "applied": lambda: [JobApplication.applied_on.desc().nulls_last()],
            "company": lambda: [func.lower(JobApplication.company)],
        },
        filters={"status": eq_filter(JobApplication.status)},
        owned_refs={"resume_id": Resume},
        before_save=_applied_default,
    ),
    CrudSpec(
        model=Interview,
        read=InterviewRead,
        create=InterviewCreate,
        update=InterviewUpdate,
        prefix="/interviews",
        label="Interview",
        tag="career",
        default_order=lambda: [Interview.scheduled_at],
        filters={
            "application_id": eq_filter(Interview.application_id, uuid.UUID),
            "outcome": eq_filter(Interview.outcome),
        },
        owned_refs={"application_id": JobApplication},
    ),
    CrudSpec(
        model=InterviewQuestion,
        read=QuestionRead,
        create=QuestionCreate,
        update=QuestionUpdate,
        prefix="/questions",
        label="Question",
        tag="career",
        search_fields=("question", "topic", "answer"),
        default_order=lambda: [InterviewQuestion.confidence, InterviewQuestion.last_practiced_at.nulls_first()],
        sort_options={"recent": lambda: [InterviewQuestion.created_at.desc()]},
        filters={"topic": eq_filter(InterviewQuestion.topic)},
    ),
]


@router.get("/overview", tags=["career"])
def overview(db: DbSession, user: CurrentUser) -> dict[str, Any]:
    by_status = dict(
        db.execute(
            select(JobApplication.status, func.count())
            .where(JobApplication.user_id == user.id)
            .group_by(JobApplication.status)
        ).all()
    )
    today = local_today(user.preferences.timezone)
    follow_ups = db.scalars(
        select(JobApplication)
        .where(
            JobApplication.user_id == user.id,
            JobApplication.follow_up_on <= today + timedelta(days=7),
            JobApplication.status.not_in(("rejected", "withdrawn", "accepted")),
        )
        .order_by(JobApplication.follow_up_on)
        .limit(10)
    ).all()
    interviews = db.execute(
        select(Interview, JobApplication)
        .join(JobApplication, JobApplication.id == Interview.application_id)
        .where(
            Interview.user_id == user.id,
            Interview.scheduled_at >= utcnow() - timedelta(hours=2),
            Interview.outcome == "pending",
        )
        .order_by(Interview.scheduled_at)
        .limit(10)
    ).all()
    topics = db.execute(
        select(InterviewQuestion.topic, func.count(), func.avg(InterviewQuestion.confidence))
        .where(InterviewQuestion.user_id == user.id)
        .group_by(InterviewQuestion.topic)
    ).all()
    return {
        "by_status": by_status,
        "total": sum(by_status.values()),
        "follow_ups": [ApplicationRead.model_validate(a).model_dump(mode="json") for a in follow_ups],
        "upcoming_interviews": [
            {**InterviewRead.model_validate(i).model_dump(mode="json"), "company": a.company, "role": a.role}
            for i, a in interviews
        ],
        "question_topics": [{"topic": t, "count": n, "avg_confidence": round(float(c or 0), 1)} for t, n, c in topics],
    }


@router.post("/questions/{question_id}/practice", response_model=QuestionRead, tags=["career"])
def practice_question(question_id: uuid.UUID, data: QuestionPractice, db: DbSession, user: CurrentUser) -> QuestionRead:
    q = OwnedRepository(db, InterviewQuestion, user.id).get(question_id)
    if q is None:
        raise NotFoundError("Question not found")
    q.confidence = data.confidence
    q.times_practiced += 1
    q.last_practiced_at = utcnow()
    db.add(QuestionPracticeLog(user_id=user.id, question_id=q.id, confidence=data.confidence, notes=data.notes))
    db.commit()
    db.refresh(q)
    return QuestionRead.model_validate(q)


@router.get("/questions/{question_id}/practice", tags=["career"])
def practice_history(question_id: uuid.UUID, db: DbSession, user: CurrentUser) -> list[dict[str, Any]]:
    if OwnedRepository(db, InterviewQuestion, user.id).get(question_id) is None:
        raise NotFoundError("Question not found")
    rows = db.scalars(
        select(QuestionPracticeLog)
        .where(QuestionPracticeLog.question_id == question_id, QuestionPracticeLog.user_id == user.id)
        .order_by(QuestionPracticeLog.created_at.desc())
        .limit(50)
    ).all()
    return [{"confidence": r.confidence, "notes": r.notes, "at": r.created_at.isoformat()} for r in rows]


for _spec in specs:
    router.include_router(build_crud_router(_spec))
