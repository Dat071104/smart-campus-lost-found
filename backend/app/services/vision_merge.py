from __future__ import annotations

from typing import TypedDict

from app.services.ocr_gateway import OCRResult
from app.services.vision_gateway import VisionSuggestionResult


class AutofillDraft(TypedDict):
    category: str
    description: str


def merge_ocr_and_vision_suggestions(
    ocr_result: OCRResult,
    vision_result: VisionSuggestionResult,
) -> AutofillDraft:
    category = vision_result["category"] if vision_result["ok"] else ""

    vision_description = vision_result["description"] if vision_result["ok"] else ""
    if vision_description:
        return {"category": category, "description": vision_description}

    if ocr_result["ok"] and ocr_result["text"]:
        return {"category": category, "description": ocr_result["text"]}

    return {"category": category, "description": ""}
