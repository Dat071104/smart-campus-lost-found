from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from app.evaluation.phase11d_c.task_contracts import TASK_IDS


REQUIRED_BUNDLE_KEYS = ("phase", "version", "no_model_run", "cases")
REQUIRED_CASE_KEYS = ("id", "task", "locale", "synthetic", "input", "expected")
ALLOWED_LOCALES = {"vi", "en"}


def default_sample_cases_path() -> Path:
    return Path(__file__).with_name("sample_cases.json")


def load_sample_cases(path: Path | None = None) -> dict[str, Any]:
    target = path or default_sample_cases_path()
    with target.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    errors = validate_sample_bundle(payload)
    if errors:
        joined = "; ".join(errors)
        raise ValueError(f"Invalid Phase 11D-C sample cases: {joined}")
    return payload


def validate_sample_bundle(payload: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_BUNDLE_KEYS:
        if key not in payload:
            errors.append(f"missing bundle key: {key}")

    phase = payload.get("phase")
    if phase != "11D-C":
        errors.append("phase must be '11D-C'")

    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append("cases must be a non-empty list")
        return errors

    seen_ids: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, Mapping):
            errors.append(f"case {index} must be an object")
            continue
        errors.extend(_validate_case(case, index=index, seen_ids=seen_ids))
    return errors


def _validate_case(
    case: Mapping[str, Any],
    *,
    index: int,
    seen_ids: set[str],
) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_CASE_KEYS:
        if key not in case:
            errors.append(f"case {index} missing key: {key}")

    case_id = case.get("id")
    if not isinstance(case_id, str) or not case_id:
        errors.append(f"case {index} has invalid id")
    elif case_id in seen_ids:
        errors.append(f"duplicate case id: {case_id}")
    else:
        seen_ids.add(case_id)

    task = case.get("task")
    if task not in TASK_IDS:
        errors.append(f"case {index} has unknown task: {task}")

    locale = case.get("locale")
    if locale not in ALLOWED_LOCALES:
        errors.append(f"case {index} has unsupported locale: {locale}")

    if case.get("synthetic") is not True:
        errors.append(f"case {index} must set synthetic=true")

    if not isinstance(case.get("input"), Mapping):
        errors.append(f"case {index} input must be an object")

    expected = case.get("expected")
    if not isinstance(expected, Mapping):
        errors.append(f"case {index} expected must be an object")
    else:
        if "output_mode" not in expected:
            errors.append(f"case {index} expected missing output_mode")
        if "fallback" not in expected:
            errors.append(f"case {index} expected missing fallback")

    return errors
