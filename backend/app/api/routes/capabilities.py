import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.ai_availability import ai_features_enabled
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.capabilities import CapabilitiesResponse
from app.services.usage_store import DBUsageStore

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/capabilities", response_model=CapabilitiesResponse)
def get_capabilities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CapabilitiesResponse:
    """Return AI capability flags for the authenticated user.

    Reflects *actual* usability for this user, not only environment config:
    when AI is enabled and governance (access-code gate) is active, flags are
    true only if the user has an active redemption. Fail closed on store errors.
    Never exposes provider names, access codes, or entitlement internals.
    """
    settings = get_settings()
    enabled = ai_features_enabled(settings)
    if not enabled:
        return CapabilitiesResponse(
            text_ai_suggest=False,
            vision_suggest=False,
        )

    # When governance is off, any authenticated user may use AI (pytest/local).
    if not settings.ai_quota_enabled:
        return CapabilitiesResponse(
            text_ai_suggest=True,
            vision_suggest=True,
        )

    # Governance on: capability must match the access-code gate used by text/vision.
    try:
        store = DBUsageStore()
        entitled = store.user_has_active_redemption(user_id=current_user.id, db=db)
    except Exception:  # noqa: BLE001 — fail closed; no exception text to clients
        logger.error("Capabilities: entitlement check failed — failing closed.")
        entitled = False

    return CapabilitiesResponse(
        text_ai_suggest=entitled,
        vision_suggest=entitled,
    )
