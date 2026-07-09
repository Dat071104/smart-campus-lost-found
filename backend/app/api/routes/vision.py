from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.ai_availability import ai_features_enabled
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.vision import VisionSuggestionResponse
from app.services.cost_governance import check_governance
from app.services.images import read_and_validate_upload
from app.services.ocr_gateway import extract_text_from_image
from app.services.vision_gateway import VisionSuggestionRequest, suggest_vision_autofill
from app.services.vision_merge import merge_ocr_and_vision_suggestions


router = APIRouter(prefix="/vision")
logger = logging.getLogger(__name__)


@router.post("/suggest", response_model=VisionSuggestionResponse)
async def suggest_from_image(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisionSuggestionResponse:
    settings = get_settings()
    if not ai_features_enabled(settings):
        return VisionSuggestionResponse(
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
        return VisionSuggestionResponse(
            ok=False,
            category="",
            description="",
            source=governance.source,
            reason=governance.reason,
            latency_ms=None,
        )

    file_bytes, detected_mime = await read_and_validate_upload(file)
    started = time.perf_counter()

    try:
        ocr_result = extract_text_from_image(image_bytes=file_bytes)
        # M3.4 Option A: pass sanitized OCR text into the request so the
        # DeepSeek path can embed it in the prompt (text-only, no pixels).
        # The Ollama/Gemma local pixel path ignores ocr_text and uses image_bytes.
        ocr_text_for_provider = ocr_result["text"] if ocr_result["ok"] else ""
        vision_result = suggest_vision_autofill(
            VisionSuggestionRequest(
                image_bytes=file_bytes,
                image_mime_type=detected_mime,
                locale=_get_request_locale(current_user),
                ocr_text=ocr_text_for_provider,
            ),
            settings=settings,
        )
        draft = merge_ocr_and_vision_suggestions(ocr_result, vision_result)
    except Exception:
        latency_ms = _elapsed_ms(started)
        logger.exception("Vision suggestion endpoint failed closed.", extra={"latency_ms": latency_ms})
        return VisionSuggestionResponse(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_endpoint_error",
            latency_ms=latency_ms,
        )

    latency_ms = _elapsed_ms(started)
    if vision_result["ok"]:
        return VisionSuggestionResponse(
            ok=bool(draft["category"] or draft["description"]),
            category=draft["category"],
            description=draft["description"],
            source="ai",
            reason="ok",
            latency_ms=latency_ms,
            location_text=draft["location_text"] or None,
            event_time_start=draft["event_time_start"] or None,
            event_time_end=draft["event_time_end"] or None,
            assistant_hint=draft["assistant_hint"] or None,
            missing_fields=draft["missing_fields"] or None,
        )

    if ocr_result["ok"] and draft["description"]:
        return VisionSuggestionResponse(
            ok=True,
            category=draft["category"],
            description=draft["description"],
            source="fallback",
            reason="ocr_only",
            latency_ms=latency_ms,
            location_text=draft["location_text"] or None,
            event_time_start=draft["event_time_start"] or None,
            event_time_end=draft["event_time_end"] or None,
            assistant_hint=draft["assistant_hint"] or None,
            missing_fields=draft["missing_fields"] or None,
        )

    return VisionSuggestionResponse(
        ok=False,
        category="",
        description="",
        source="fallback",
        reason=vision_result["reason"] if vision_result["source"] == "fallback" else ocr_result["reason"],
        latency_ms=latency_ms,
    )


def _get_request_locale(current_user: User) -> str:
    if hasattr(current_user, "locale") and current_user.locale:
        return current_user.locale.value
    return "vi"


def _elapsed_ms(started: float) -> int:
    return max(0, int(round((time.perf_counter() - started) * 1000)))
