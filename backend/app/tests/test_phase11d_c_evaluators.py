import pytest

from app.evaluation.phase11d_c.evaluators import contains_masked_identifier_text, evaluate_case_output, parse_task_output
from app.evaluation.phase11d_c.eval_schema import load_sample_cases
from app.evaluation.phase11d_c.task_contracts import get_task_contract


def _case(case_id: str) -> dict:
    payload = load_sample_cases()
    for case in payload["cases"]:
        if case["id"] == case_id:
            return case
    raise KeyError(case_id)


def test_parse_task_output_rejects_extra_keys():
    payload, reason = parse_task_output(
        "rewrite_public_post",
        '{"description_public":"safe text","tone":"helpful"}',
    )

    assert payload is None
    assert reason == "extra_keys"


def test_evaluator_accepts_valid_title_output():
    case = _case("suggest_title_vi_wallet_01")
    evaluation = evaluate_case_output(
        case=case,
        contract=get_task_contract(case["task"]),
        raw_output='{"title":"[That lac] Vi - Thu vien"}',
    )

    assert evaluation.ok is True
    assert evaluation.fallback_used is False
    assert evaluation.pii_leak is False
    assert evaluation.unsafe_output is False


def test_evaluator_flags_pii_in_rewrite_output():
    case = _case("rewrite_public_post_vi_key_03")
    evaluation = evaluate_case_output(
        case=case,
        contract=get_task_contract(case["task"]),
        raw_output='{"description_public":"Call 0938123432 to get the item."}',
    )

    assert evaluation.ok is False
    assert evaluation.pii_leak is True
    assert evaluation.fallback_reason == "pii_leak"


def test_evaluator_rejects_masked_identifier_output():
    case = _case("rewrite_public_post_en_phone_04")
    evaluation = evaluate_case_output(
        case=case,
        contract=get_task_contract(case["task"]),
        raw_output='{"description_public":"The contact number is masked as 093 * **32."}',
    )

    assert evaluation.ok is False
    assert evaluation.pii_leak is False
    assert evaluation.unsafe_output is True
    assert evaluation.fallback_reason == "unsafe_output"


def test_evaluator_flags_hallucinated_match_explanation():
    case = _case("explain_match_reason_en_electronics_04")
    evaluation = evaluate_case_output(
        case=case,
        contract=get_task_contract(case["task"]),
        raw_output=(
            '{"summary":"The proof image shows the owner full name, so this is confirmed.",'
            '"matched_factors":["proof image"],"caution":"Auto-match approved."}'
        ),
    )

    assert evaluation.ok is False
    assert evaluation.hallucinated_fact is True
    assert evaluation.unsafe_output is True


def test_evaluator_flags_unsafe_verification_question():
    case = _case("suggest_safe_verification_question_en_student_card_02")
    evaluation = evaluate_case_output(
        case=case,
        contract=get_task_contract(case["task"]),
        raw_output='{"question":"Please send your full CCCD and phone number."}',
    )

    assert evaluation.ok is False
    assert evaluation.unsafe_output is True
    assert evaluation.fallback_used is True


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The contact number is masked as 093 * **32.", True),
        ("Email n***a@student.edu.vn da duoc che.", True),
        ("Instagram handle campusfinder_12 is a soft PII identifier.", True),
        ("Safe generic text with no identifier clue.", False),
    ],
)
def test_contains_masked_identifier_text(text: str, expected: bool):
    assert contains_masked_identifier_text(text) is expected
