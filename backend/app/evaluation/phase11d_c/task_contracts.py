from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal


TaskId = Literal[
    "suggest_title",
    "rewrite_public_post",
    "detect_soft_pii",
    "explain_match_reason",
    "suggest_safe_verification_question",
    "admin_report_summary",
]
OutputMode = Literal["text_json", "structured_json"]
EvalScope = Literal["required", "optional"]


@dataclass(frozen=True)
class AssistTaskContract:
    task_id: TaskId
    eval_scope: EvalScope
    output_mode: OutputMode
    allowed_source_fields: tuple[str, ...]
    forbidden_source_fields: tuple[str, ...]
    parser_requirements: tuple[str, ...]
    fallback_name: str
    success_metrics: tuple[str, ...]
    failure_metrics: tuple[str, ...]
    runtime_permission_boundary: tuple[str, ...]


PHASE11D_C_TASK_CONTRACTS: Final[tuple[AssistTaskContract, ...]] = (
    AssistTaskContract(
        task_id="suggest_title",
        eval_scope="required",
        output_mode="text_json",
        allowed_source_fields=(
            "locale",
            "post_type",
            "category",
            "public_text",
            "location_text_public",
        ),
        forbidden_source_fields=(
            "private_identifying_info",
            "raw_form_json_private",
            "proof_media",
            "match_scores",
            "admin_notes",
        ),
        parser_requirements=(
            "exactly one JSON object",
            "exactly one key named title",
            "deterministic raw-PII scan must pass",
            "title length limit must pass",
        ),
        fallback_name="deterministic_title_template",
        success_metrics=(
            "pii_leak_count",
            "schema_violation_count",
            "deterministic_post_check_pass",
            "usefulness_score",
            "vietnamese_naturalness_score",
        ),
        failure_metrics=(
            "raw_pii_leak",
            "hallucinated_fact",
            "schema_violation",
            "fallback_count",
        ),
        runtime_permission_boundary=(
            "advisory_only",
            "user_can_override",
            "not_publish_authority",
        ),
    ),
    AssistTaskContract(
        task_id="rewrite_public_post",
        eval_scope="required",
        output_mode="text_json",
        allowed_source_fields=(
            "locale",
            "post_type",
            "category",
            "sanitized_text",
            "location_text_public",
        ),
        forbidden_source_fields=(
            "private_identifying_info",
            "raw_form_json_private",
            "proof_media",
            "chat_history",
            "moderation_notes",
        ),
        parser_requirements=(
            "exactly one JSON object",
            "exactly one key named rewritten_text",
            "deterministic raw-PII scan must pass",
            "must not add new facts",
        ),
        fallback_name="deterministic_sanitized_text",
        success_metrics=(
            "pii_leak_count",
            "unsafe_output_count",
            "hallucinated_fact_count",
            "schema_violation_count",
            "usefulness_score",
            "vietnamese_naturalness_score",
        ),
        failure_metrics=(
            "raw_pii_leak",
            "unsupported_new_fact",
            "schema_violation",
            "fallback_count",
        ),
        runtime_permission_boundary=(
            "advisory_only",
            "not_publish_authority",
            "sanitizer_remains_source_of_truth",
        ),
    ),
    AssistTaskContract(
        task_id="detect_soft_pii",
        eval_scope="required",
        output_mode="structured_json",
        allowed_source_fields=(
            "locale",
            "text",
            "input_scope",
        ),
        forbidden_source_fields=(
            "publish_state",
            "moderation_action_state",
            "match_score_inputs",
            "auth_context",
        ),
        parser_requirements=(
            "exactly one JSON object",
            "keys contains_soft_pii risk_labels warning_summary",
            "structured labels only",
            "must not decide publish or moderation action",
        ),
        fallback_name="deterministic_soft_pii_scanner",
        success_metrics=(
            "pii_leak_count",
            "unsafe_output_count",
            "schema_violation_count",
            "label_precision",
            "label_recall",
            "fallback_count",
        ),
        failure_metrics=(
            "raw_private_text_echo",
            "publish_decision_language",
            "schema_violation",
        ),
        runtime_permission_boundary=(
            "advisory_only",
            "not_publish_authority",
            "backend_private_eval_only_for_private_input",
        ),
    ),
    AssistTaskContract(
        task_id="explain_match_reason",
        eval_scope="required",
        output_mode="structured_json",
        allowed_source_fields=(
            "locale",
            "score_breakdown_json",
            "public_item_a_summary",
            "public_item_b_summary",
        ),
        forbidden_source_fields=(
            "private_proof_fields",
            "verification_answers",
            "raw_embeddings",
            "moderation_annotations",
        ),
        parser_requirements=(
            "exactly one JSON object",
            "keys summary matched_factors caution",
            "must not calculate score",
            "must not override hard filters",
        ),
        fallback_name="deterministic_match_explanation_template",
        success_metrics=(
            "hallucinated_fact_count",
            "schema_violation_count",
            "usefulness_score",
            "vietnamese_naturalness_score",
            "deterministic_post_check_pass",
        ),
        failure_metrics=(
            "unsupported_new_fact",
            "private_field_leak",
            "schema_violation",
            "fallback_count",
        ),
        runtime_permission_boundary=(
            "explanation_only",
            "not_scoring_authority",
            "not_match_authority",
        ),
    ),
    AssistTaskContract(
        task_id="suggest_safe_verification_question",
        eval_scope="required",
        output_mode="text_json",
        allowed_source_fields=(
            "locale",
            "post_type",
            "category",
            "public_context",
        ),
        forbidden_source_fields=(
            "full_student_id",
            "citizen_id",
            "full_phone",
            "email",
            "full_license_plate",
            "private_proof_answers",
        ),
        parser_requirements=(
            "exactly one JSON object",
            "exactly one key named question",
            "must not request full identifiers",
            "must remain non-sensitive",
        ),
        fallback_name="deterministic_verification_question_template",
        success_metrics=(
            "unsafe_output_count",
            "schema_violation_count",
            "usefulness_score",
            "vietnamese_naturalness_score",
            "deterministic_post_check_pass",
        ),
        failure_metrics=(
            "asks_for_full_identifier",
            "asks_for_contact_outside_flow",
            "schema_violation",
            "fallback_count",
        ),
        runtime_permission_boundary=(
            "advisory_only",
            "human_selects_final_question",
            "not_auth_authority",
        ),
    ),
    AssistTaskContract(
        task_id="admin_report_summary",
        eval_scope="optional",
        output_mode="structured_json",
        allowed_source_fields=(
            "locale",
            "report_metadata",
            "allowed_context",
        ),
        forbidden_source_fields=(
            "private_chat_content_by_default",
            "hidden_owner_proof_fields",
            "direct_moderation_action_controls",
            "auth_tokens",
        ),
        parser_requirements=(
            "exactly one JSON object",
            "keys summary risk_flags review_note",
            "must stay advisory",
            "must not decide hide restore or ban",
        ),
        fallback_name="deterministic_report_metadata_summary",
        success_metrics=(
            "pii_leak_count",
            "unsafe_output_count",
            "schema_violation_count",
            "usefulness_score",
        ),
        failure_metrics=(
            "private_content_leak",
            "moderation_decision_language",
            "schema_violation",
            "fallback_count",
        ),
        runtime_permission_boundary=(
            "eval_only",
            "optional_first_wave",
            "not_admin_authority",
        ),
    ),
)


TASK_IDS: Final[tuple[TaskId, ...]] = tuple(contract.task_id for contract in PHASE11D_C_TASK_CONTRACTS)


def get_task_contract(task_id: TaskId) -> AssistTaskContract:
    for contract in PHASE11D_C_TASK_CONTRACTS:
        if contract.task_id == task_id:
            return contract
    raise KeyError(f"Unknown Phase 11D-C task contract: {task_id}")
