from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.ai_availability import ai_features_enabled
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.text_ai import TextSuggestionRequest, TextSuggestionResponse
from app.services.cost_governance import check_governance
from app.services.local_ai_category_gateway import (
    CategorySuggestionRequest,
    suggest_category_ai,
    suggest_text_autofill,
)
from app.services.sanitizer import contains_raw_pii, sanitize_text


router = APIRouter(prefix="/text-ai")
logger = logging.getLogger(__name__)


@router.post("/suggest", response_model=TextSuggestionResponse)
async def suggest_from_text(
    payload: TextSuggestionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TextSuggestionResponse:
    settings = get_settings()
    if not ai_features_enabled(settings):
        return TextSuggestionResponse(
            ok=False,
            category="",
            description="",
            source="disabled",
            reason="disabled",
            latency_ms=None,
        )

    governance = check_governance(
        user_id=current_user.id,
        ip_address=request.client.host if request.client else "unknown",
        db=db,
    )
    if not governance.allowed:
        return TextSuggestionResponse(
            ok=False,
            category="",
            description="",
            source=governance.source,
            reason=governance.reason,
            latency_ms=None,
        )

    sanitized_description = sanitize_text(payload.description)
    started = time.perf_counter()

    if not sanitized_description or contains_raw_pii(sanitized_description):
        latency_ms = _elapsed_ms(started)
        logger.warning(
            "Text AI suggestion request rejected by raw-PII guard.",
            extra={"latency_ms": latency_ms},
        )
        return TextSuggestionResponse(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_pii_detected",
            latency_ms=latency_ms,
        )

    try:
        # Stage B: try expanded text autofill first (extracts all fields)
        autofill_result = suggest_text_autofill(
            CategorySuggestionRequest(
                sanitized_text=sanitized_description,
                locale=_get_request_locale(current_user),
            ),
            settings=settings,
        )
    except Exception:
        latency_ms = _elapsed_ms(started)
        logger.exception("Text AI suggestion endpoint failed closed.", extra={"latency_ms": latency_ms})
        return TextSuggestionResponse(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_endpoint_error",
            latency_ms=latency_ms,
        )

    latency_ms = _elapsed_ms(started)
    category = autofill_result["category"] or ""

    if autofill_result["ok"]:
        return TextSuggestionResponse(
            ok=True,
            category=category,
            description=autofill_result["description"] or sanitized_description,
            source="ai",
            reason="ok_description_is_sanitized_input",
            latency_ms=latency_ms,
            location_text=autofill_result["location_text"] or None,
            event_time_start=autofill_result["event_time_start"] or None,
            event_time_end=autofill_result["event_time_end"] or None,
            assistant_hint=autofill_result["assistant_hint"] or None,
            missing_fields=autofill_result["missing_fields"] or None,
        )

    # Fallback: use old category-only path when autofill fails
    if autofill_result["source"] == "fallback" and autofill_result["reason"] == "fallback_pii_detected":
        return TextSuggestionResponse(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_pii_detected",
            latency_ms=latency_ms,
        )

    return TextSuggestionResponse(
        ok=True,
        category="",
        description=sanitized_description,
        source="fallback",
        reason=autofill_result["reason"],
        latency_ms=latency_ms,
    )


def _get_request_locale(current_user: User) -> str:
    if hasattr(current_user, "locale") and current_user.locale:
        return current_user.locale.value
    return "vi"


def _elapsed_ms(started: float) -> int:
    return max(0, int(round((time.perf_counter() - started) * 1000)))
