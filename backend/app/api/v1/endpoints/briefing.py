from datetime import date

from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import CurrentUser, DbSession
from app.models import BriefingDismissal
from app.services import briefing_service
from app.utils.time import local_today

router = APIRouter(prefix="/briefing", tags=["briefing"])


class Dismiss(BaseModel):
    item_key: str = Field(min_length=3, max_length=120, pattern=r"^[a-z_]+:[0-9a-f-]{36}$")


@router.get("/daily", response_model=briefing_service.DailyBriefing)
def daily(db: DbSession, user: CurrentUser) -> briefing_service.DailyBriefing:
    return briefing_service.daily_briefing(db, user)


@router.post("/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss(data: Dismiss, db: DbSession, user: CurrentUser) -> None:
    """Hides a non-actionable suggestion from today's briefing (it returns tomorrow if still relevant)."""
    db.execute(
        insert(BriefingDismissal)
        .values(user_id=user.id, day=local_today(user.preferences.timezone), item_key=data.item_key)
        .on_conflict_do_nothing()
    )
    db.commit()


@router.get("/weekly", response_model=briefing_service.WeeklyReview)
def weekly(db: DbSession, user: CurrentUser, week_start: date | None = None) -> briefing_service.WeeklyReview:
    return briefing_service.weekly_review(db, user, week_start)
