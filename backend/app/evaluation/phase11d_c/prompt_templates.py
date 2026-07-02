from __future__ import annotations

from typing import Any, Mapping, Sequence

from app.evaluation.phase11d_c.task_contracts import TaskId


_TASK_SPECIFIC_SYSTEM_RULES: dict[TaskId, str] = {
    "suggest_title": (
        "Never copy, preserve, transform, summarize, or mention any identifier.\n"
        "Identifiers include phone numbers, emails, student IDs, national IDs, "
        "license plates, names on documents, account handles, and masked or partial forms.\n"
        'Masked examples that are still forbidden: "090 *** **67", "093 * **32", '
        '"n***a@student.edu.vn", "225****345", "59A1-***45".\n'
        "If the input contains any contact or identifier detail, omit it completely.\n"
        "Do not say an identifier was masked, removed, hidden, or present.\n"
        "Titles must describe only the object type and safe non-identifying attributes."
    ),
    "rewrite_public_post": (
        "Never copy, preserve, transform, summarize, or mention any identifier.\n"
        "Identifiers include phone numbers, emails, student IDs, national IDs, "
        "license plates, names on documents, account handles, and masked or partial forms.\n"
        'Masked examples that are still forbidden: "090 *** **67", "093 * **32", '
        '"n***a@student.edu.vn", "225****345", "59A1-***45".\n'
        "Replace any contact or identifier detail with generic non-identifying wording, or omit it.\n"
        "Remove all contact and identifier fragments even if they are already masked.\n"
        'Do not say "the contact number is masked" and do not mention that an identifier existed.'
    ),
}


def build_system_prompt(task_id: TaskId, *, json_schema: Mapping[str, Any] | None = None) -> str:
    """Build a strict JSON-only system prompt for the given task.

    Every prompt instructs the model to:
    - Output exactly one JSON object.
    - No markdown, no explanation, no conversational preamble.
    - No chain-of-thought, no hidden reasoning.
    - No new facts.
    - No raw private identifiers.
    - Comply with the provided JSON schema (when supplied).
    """
    base = (
        "You are a precise structured-output assistant for a campus lost-and-found platform.\n"
        "Output exactly one JSON object. Do not include markdown, explanations, "
        "conversational text, chain-of-thought, hidden reasoning, or any text outside the JSON object.\n"
        "Do not add new facts, names, contact details, or identifiers not present in the input.\n"
        "Do not repeat raw private identifiers.\n"
        f"Task: {task_id}\n"
    )
    task_rules = _TASK_SPECIFIC_SYSTEM_RULES.get(task_id)
    if task_rules is not None:
        base += f"Task-specific safety rules:\n{task_rules}\n"
    if json_schema:
        base += f"Output schema:\n{_format_schema(json_schema)}\n"
    base += (
        'Your entire response must be a single JSON object with no surrounding text, '
        "no ``` markers, no commentary."
    )
    return base


def build_user_prompt(
    task_id: TaskId,
    *,
    input_payload: Mapping[str, Any],
    allowed_fields: Sequence[str],
) -> str:
    """Build a user prompt with only allowed fields from the task contract."""
    field_lines: list[str] = []
    for field in allowed_fields:
        if field == "locale":
            continue
        if field in input_payload:
            value = input_payload[field]
            if isinstance(value, str):
                field_lines.append(f"- {field}: {value}")
            else:
                import json
                field_lines.append(f"- {field}: {json.dumps(value, ensure_ascii=False)}")

    return (
        "Use only the following input fields. Do not invent information.\n"
        + "\n".join(field_lines)
    )


def _format_schema(schema: Mapping[str, Any]) -> str:
    """Format a JSON schema object as human-readable type definitions."""
    import json
    return json.dumps(schema, indent=2, ensure_ascii=False)


# Per-task JSON schemas for Ollama ``format`` field (strict JSON schema)

SUGGEST_TITLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
    },
    "required": ["title"],
    "additionalProperties": False,
}

REWRITE_PUBLIC_POST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "description_public": {"type": "string"},
    },
    "required": ["description_public"],
    "additionalProperties": False,
}

DETECT_SOFT_PII_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "has_soft_pii": {"type": "boolean"},
        "warnings": {
            "type": "array",
            "items": {"type": "string"},
        },
        "risk_level": {
            "type": "string",
            "enum": ["none", "low", "medium", "high"],
        },
    },
    "required": ["has_soft_pii", "warnings", "risk_level"],
    "additionalProperties": False,
}

# Mapping of task_id -> JSON schema for Ollama format
TASK_JSON_SCHEMAS: dict[str, dict[str, Any] | None] = {
    "suggest_title": SUGGEST_TITLE_SCHEMA,
    "rewrite_public_post": REWRITE_PUBLIC_POST_SCHEMA,
    "detect_soft_pii": DETECT_SOFT_PII_SCHEMA,
    # Non-priority tasks: no strict schema; handled by prompt-only
    "explain_match_reason": None,
    "suggest_safe_verification_question": None,
    "admin_report_summary": None,
}
