from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.services.ai.provider import get_ai_provider
from app.services.documents_service import ocr_available
from app.services.email import get_email_sender

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/ai-status")
def ai_status(user: CurrentUser) -> dict[str, object]:
    provider = get_ai_provider()
    return {
        "provider": provider.name,
        "model": provider.model,
        "configured": provider.is_configured(),
        "assistant_available": provider.is_configured(),
        "personal_data_allowed": user.settings.privacy_ai_use_personal_data,
    }


@router.get("/capabilities")
def capabilities(_: CurrentUser) -> dict[str, object]:
    """Which optional integrations this server has, so the UI can explain what's unavailable."""
    s = get_settings()
    return {
        "ai": get_ai_provider().is_configured(),
        "email": get_email_sender().is_configured(),
        "ocr": ocr_available(),
        "virus_scanning": bool(s.clamav_host),
        "max_upload_mb": s.max_upload_mb,
        "storage_quota_mb": s.user_storage_quota_mb,
        "version": "2.0.0",
    }
