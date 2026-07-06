from fastapi import APIRouter, Depends

from app.api.deps.auth import get_current_user
from app.core.ai_availability import ai_features_enabled
from app.core.config import get_settings
from app.models.user import User
from app.schemas.capabilities import CapabilitiesResponse

router = APIRouter()


@router.get("/capabilities", response_model=CapabilitiesResponse)
def get_capabilities(_current_user: User = Depends(get_current_user)) -> CapabilitiesResponse:
    settings = get_settings()
    enabled = ai_features_enabled(settings)
    return CapabilitiesResponse(
        text_ai_suggest=enabled,
        vision_suggest=enabled,
    )
