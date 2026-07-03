from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Final, TypedDict

from app.models.enums import PostCategory, enum_values
from app.services.sanitizer import contains_raw_pii


ALLOWED_CATEGORIES: Final[frozenset[str]] = frozenset(enum_values(PostCategory))
_THINK_BLOCK_PATTERN = re.compile(r"<think>.*?</think>", flags=re.DOTALL)
_MARKDOWN_JSON_FENCE_PATTERN = re.compile(r"^```(?:json)?\s*|\s*```$", flags=re.IGNORECASE)


class CategoryParseResult(TypedDict):
    ok: bool
    category: str | None
    reason: str


class JSONParseResult(TypedDict):
    ok: bool
    payload: dict[str, object] | None
    reason: str


UnsafeTextScanner = Callable[[str], bool]


def parse_json_object_output(raw_output: str | None) -> JSONParseResult:
    """Parse untrusted model output into exactly one JSON object."""
    if raw_output is None or not raw_output.strip():
        return _json_result(ok=False, payload=None, reason="empty_output")

    normalized = _strip_known_wrappers(raw_output).strip()
    if not normalized:
        return _json_result(ok=False, payload=None, reason="no_json_object")
    if not normalized.startswith("{"):
        return _json_result(ok=False, payload=None, reason="no_json_object")

    try:
        payload, end_index = json.JSONDecoder().raw_decode(normalized)
    except json.JSONDecodeError:
        return _json_result(ok=False, payload=None, reason="invalid_json")

    if not isinstance(payload, dict):
        return _json_result(ok=False, payload=None, reason="invalid_json")

    trailing = normalized[end_index:].lstrip()
    if trailing:
        if trailing.startswith("{"):
            return _json_result(ok=False, payload=None, reason="multiple_json_objects")
        return _json_result(ok=False, payload=None, reason="invalid_json")

    return _json_result(ok=True, payload=payload, reason="ok")


def parse_category_output(
    raw_output: str | None,
    *,
    unsafe_scanner: UnsafeTextScanner | None = None,
) -> CategoryParseResult:
    """Parse untrusted category-model output into a strict deterministic contract."""
    if raw_output is None or not raw_output.strip():
        return _result(ok=False, category=None, reason="empty_output")

    safety_reason = _scan_raw_output(raw_output, unsafe_scanner=unsafe_scanner)
    if safety_reason is not None:
        return _result(ok=False, category=None, reason=safety_reason)

    parsed = parse_json_object_output(raw_output)
    if not parsed["ok"] or parsed["payload"] is None:
        return _result(ok=False, category=None, reason=parsed["reason"])

    return _validate_payload(parsed["payload"])


def _scan_raw_output(
    raw_output: str,
    *,
    unsafe_scanner: UnsafeTextScanner | None,
) -> str | None:
    if contains_raw_pii(raw_output):
        return "pii_detected"

    # TODO(phase11d-a): wire a repo-owned deterministic unsafe-text scanner here
    # when one exists outside the runtime model path.
    if unsafe_scanner is not None and unsafe_scanner(raw_output):
        return "unsafe_output"

    return None


def _strip_known_wrappers(raw_output: str) -> str:
    without_think = _THINK_BLOCK_PATTERN.sub("", raw_output)
    without_tool_tags = without_think.replace("<tool_call>", "").replace("</tool_call>", "")
    return _MARKDOWN_JSON_FENCE_PATTERN.sub("", without_tool_tags)


def _validate_payload(payload: dict[object, object]) -> CategoryParseResult:
    if "category" not in payload:
        return _result(ok=False, category=None, reason="missing_category")

    if len(payload) != 1:
        return _result(ok=False, category=None, reason="extra_keys")

    category = payload["category"]
    if not isinstance(category, str) or category not in ALLOWED_CATEGORIES:
        return _result(ok=False, category=None, reason="unknown_category")

    return _result(ok=True, category=category, reason="ok")


def _result(*, ok: bool, category: str | None, reason: str) -> CategoryParseResult:
    return {
        "ok": ok,
        "category": category,
        "reason": reason,
    }


def _json_result(*, ok: bool, payload: dict[str, object] | None, reason: str) -> JSONParseResult:
    return {
        "ok": ok,
        "payload": payload,
        "reason": reason,
    }
