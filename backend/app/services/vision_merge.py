from __future__ import annotations

from typing import TypedDict

from app.services.ocr_gateway import OCRResult
from app.services.vision_gateway import VisionSuggestionResult


class AutofillDraft(TypedDict):
    category: str
    description: str
    location_text: str
    event_time_start: str
    event_time_end: str
    assistant_hint: str
    missing_fields: list[str]


def merge_ocr_and_vision_suggestions(
    ocr_result: OCRResult,
    vision_result: VisionSuggestionResult,
) -> AutofillDraft:
    category = vision_result["category"] if vision_result["ok"] else ""
    location_text = vision_result.get("location_text", "") if vision_result["ok"] else ""
    event_time_start = vision_result.get("event_time_start", "") if vision_result["ok"] else ""
    event_time_end = vision_result.get("event_time_end", "") if vision_result["ok"] else ""
    assistant_hint = vision_result.get("assistant_hint", "") if vision_result["ok"] else ""
    missing_fields = vision_result.get("missing_fields", []) if vision_result["ok"] else []

    vision_description = vision_result["description"] if vision_result["ok"] else ""
    if vision_description:
        return {
            "category": category,
            "description": vision_description,
            "location_text": location_text,
            "event_time_start": event_time_start,
            "event_time_end": event_time_end,
            "assistant_hint": assistant_hint,
            "missing_fields": missing_fields,
        }

    if ocr_result["ok"] and ocr_result["text"]:
        return {
            "category": category,
            "description": ocr_result["text"],
            "location_text": location_text,
            "event_time_start": event_time_start,
            "event_time_end": event_time_end,
            "assistant_hint": assistant_hint,
            "missing_fields": missing_fields,
        }

    return {
        "category": category,
        "description": "",
        "location_text": location_text,
        "event_time_start": event_time_start,
        "event_time_end": event_time_end,
        "assistant_hint": assistant_hint,
        "missing_fields": missing_fields,
    }
