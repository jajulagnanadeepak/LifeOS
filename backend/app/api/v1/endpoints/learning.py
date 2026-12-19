import uuid
from typing import Any

from fastapi import APIRouter, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.crud import CrudSpec, build_crud_router, check_owned_refs, eq_filter
from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import LearningGoal, PracticeRecord, Skill, StudyPlan, StudySession, User
from app.repositories.owned import OwnedRepository
from app.schemas.learning import (
    GoalCreate,
    GoalRead,
    GoalUpdate,
    LearningOverview,
    PlanRead,
    PlanUpdate,
    PlanWithSessions,
    PracticeCreate,
    PracticeRead,
    PracticeUpdate,
    SessionComplete,
    SessionCreate,
    SessionRead,
    SessionUpdate,
    SkillCreate,
    SkillRead,
    SkillUpdate,
)
from app.services import learning_service
from app.utils.time import local_today, utcnow

router = APIRouter(prefix="/learning")


def _uuid(raw: str) -> uuid.UUID:
    return uuid.UUID(raw)


def _goal_rules(_: Session, __: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if values.get("status") == "completed":
        values["completed_at"] = (obj.completed_at if obj else None) or utcnow()
        values.setdefault("progress", 100)
    elif values.get("status") in ("active", "paused"):
        values["completed_at"] = None
    return values


def _session_rules(_: Session, __: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if "completed" in values:
        done = values.pop("completed")
        if done is True:
            values["completed_at"] = (obj.completed_at if obj else None) or utcnow()
            if values.get("actual_minutes") is None and (obj is None or obj.actual_minutes is None):
                values["actual_minutes"] = values.get("duration_minutes") or (obj.duration_minutes if obj else 30)
        elif done is False:
            values["completed_at"] = None
    if "scheduled_at" in values:
        values["reminder_notified_at"] = None
    return values


def _practice_rules(_: Session, user: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if obj is None and not values.get("practiced_on"):
        values["practiced_on"] = local_today(user.preferences.timezone)
    elif "practiced_on" in values and values["practiced_on"] is None:
        values.pop("practiced_on")
    return values


specs = [
    CrudSpec(
        model=Skill,
        read=SkillRead,
        create=SkillCreate,
        update=SkillUpdate,
        prefix="/skills",
        label="Skill",
        tag="learning",
        search_fields=("name", "category", "notes"),
        default_order=lambda: [func.lower(Skill.name)],
        filters={"category": eq_filter(Skill.category)},
    ),
    CrudSpec(
        model=LearningGoal,
        read=GoalRead,
        create=GoalCreate,
        update=GoalUpdate,
        prefix="/goals",
        label="Goal",
        tag="learning",
        search_fields=("title", "description"),
        default_order=lambda: [
            case({"active": 0, "paused": 1, "completed": 2}, value=LearningGoal.status),
            LearningGoal.target_date.nulls_last(),
        ],
        filters={"status": eq_filter(LearningGoal.status), "skill_id": eq_filter(LearningGoal.skill_id, _uuid)},
        owned_refs={"skill_id": Skill},
        before_save=_goal_rules,
    ),
    CrudSpec(
        model=StudySession,
        read=SessionRead,
        create=SessionCreate,
        update=SessionUpdate,
        prefix="/sessions",
        label="Study session",
        tag="learning",
        search_fields=("title", "notes"),
        default_order=lambda: [
            StudySession.completed_at.is_not(None),
            StudySession.scheduled_at.nulls_last(),
            StudySession.created_at.desc(),
        ],
        sort_options={
            "recent": lambda: [StudySession.completed_at.desc().nulls_last(), StudySession.created_at.desc()]
        },
        filters={
            "plan_id": eq_filter(StudySession.plan_id, _uuid),
            "skill_id": eq_filter(StudySession.skill_id, _uuid),
            "completed": lambda raw, _: (
                StudySession.completed_at.is_not(None)
                if raw.lower() in ("1", "true")
                else StudySession.completed_at.is_(None)
            ),
            "revision": lambda raw, _: StudySession.is_revision.is_(raw.lower() in ("1", "true")),
        },
        owned_refs={"plan_id": StudyPlan, "skill_id": Skill, "goal_id": LearningGoal},
        before_save=_session_rules,
    ),
    CrudSpec(
        model=PracticeRecord,
        read=PracticeRead,
        create=PracticeCreate,
        update=PracticeUpdate,
        prefix="/practice",
        label="Practice record",
        tag="learning",
        search_fields=("title", "topic", "notes", "mistakes"),
        default_order=lambda: [PracticeRecord.practiced_on.desc(), PracticeRecord.created_at.desc()],
        filters={
            "skill_id": eq_filter(PracticeRecord.skill_id, _uuid),
            "difficulty": eq_filter(PracticeRecord.difficulty),
            "status": eq_filter(PracticeRecord.status),
            "topic": eq_filter(PracticeRecord.topic),
        },
        owned_refs={"skill_id": Skill},
        before_save=_practice_rules,
    ),
]


@router.get("/overview", response_model=LearningOverview, tags=["learning"])
def overview(db: DbSession, user: CurrentUser) -> LearningOverview:
    return learning_service.overview(db, user)


@router.post("/sessions/{session_id}/complete", response_model=list[SessionRead], tags=["learning"])
def complete(session_id: uuid.UUID, data: SessionComplete, db: DbSession, user: CurrentUser) -> list[SessionRead]:
    """Completes a session. Returns the session followed by any revision sessions created."""
    s = OwnedRepository(db, StudySession, user.id).get(session_id)
    if s is None:
        raise NotFoundError("Study session not found")
    created = learning_service.complete_session(
        db, s, actual_minutes=data.actual_minutes, notes=data.notes, schedule_revisions=data.schedule_revisions
    )
    db.refresh(s)
    return [SessionRead.model_validate(x) for x in [s, *created]]


def _plans_with_counts(db: Session, plans: list[StudyPlan]) -> list[PlanRead]:
    ids = [p.id for p in plans]
    counts: dict[uuid.UUID, tuple[int, int]] = {}
    if ids:
        for pid, total, done in db.execute(
            select(StudySession.plan_id, func.count(), func.count(StudySession.completed_at))
            .where(StudySession.plan_id.in_(ids))
            .group_by(StudySession.plan_id)
        ).all():
            if pid is not None:
                counts[pid] = (int(total), int(done))
    return [
        PlanRead.model_validate(p).model_copy(
            update={"session_count": counts.get(p.id, (0, 0))[0], "completed_sessions": counts.get(p.id, (0, 0))[1]}
        )
        for p in plans
    ]


@router.get("/plans", response_model=list[PlanRead], tags=["learning"])
def list_plans(db: DbSession, user: CurrentUser) -> list[PlanRead]:
    plans = db.scalars(
        select(StudyPlan)
        .where(StudyPlan.user_id == user.id)
        .order_by(StudyPlan.status, StudyPlan.created_at.desc())
        .limit(200)
    ).all()
    return _plans_with_counts(db, list(plans))


@router.post("/plans", response_model=PlanRead, status_code=status.HTTP_201_CREATED, tags=["learning"])
def create_plan(data: PlanWithSessions, db: DbSession, user: CurrentUser) -> PlanRead:
    """Creates a plan, optionally with its sessions (used to confirm an AI-drafted plan)."""
    values = data.model_dump(exclude={"sessions"})
    check_owned_refs(db, user, values, {"goal_id": LearningGoal, "skill_id": Skill})
    plan = StudyPlan(user_id=user.id, **values)
    db.add(plan)
    db.flush()
    for s in data.sessions:
        sv = _session_rules(db, user, s.model_dump(exclude={"plan_id"}), None)
        if sv.get("skill_id") is None:
            sv["skill_id"] = plan.skill_id
        if sv.get("goal_id") is None:
            sv["goal_id"] = plan.goal_id
        check_owned_refs(db, user, sv, {"skill_id": Skill, "goal_id": LearningGoal})
        db.add(StudySession(user_id=user.id, plan_id=plan.id, **sv))
    db.commit()
    db.refresh(plan)
    return _plans_with_counts(db, [plan])[0]


def _plan(db: Session, user: User, plan_id: uuid.UUID) -> StudyPlan:
    p = OwnedRepository(db, StudyPlan, user.id).get(plan_id)
    if p is None:
        raise NotFoundError("Study plan not found")
    return p


@router.patch("/plans/{plan_id}", response_model=PlanRead, tags=["learning"])
def update_plan(plan_id: uuid.UUID, data: PlanUpdate, db: DbSession, user: CurrentUser) -> PlanRead:
    values = data.model_dump(exclude_unset=True)
    check_owned_refs(db, user, values, {"goal_id": LearningGoal, "skill_id": Skill})
    p = OwnedRepository(db, StudyPlan, user.id).update(_plan(db, user, plan_id), values)
    return _plans_with_counts(db, [p])[0]


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["learning"])
def delete_plan(plan_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    OwnedRepository(db, StudyPlan, user.id).delete(_plan(db, user, plan_id))


for _spec in specs:
    router.include_router(build_crud_router(_spec))
