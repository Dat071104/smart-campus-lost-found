from app.evaluation.phase11d_c.runner import build_prompt_payload, run_phase11d_c_eval
from app.evaluation.phase11d_c.eval_schema import load_sample_cases
from app.evaluation.phase11d_c.task_contracts import get_task_contract


def test_prompt_payload_uses_only_allowed_fields():
    case = load_sample_cases()["cases"][0]
    case = {
        **case,
        "input": {
            **case["input"],
            "private_identifying_info": "should not be exposed",
        },
    }
    contract = get_task_contract(case["task"])

    payload = build_prompt_payload(case, contract)

    assert payload.input_payload["locale"] == case["locale"]
    assert "private_identifying_info" not in payload.input_payload
    assert set(payload.input_payload.keys()) == {
        "locale",
        "post_type",
        "category",
        "public_text",
        "location_text_public",
    }


def test_mock_runner_default_mode_excludes_optional_tasks_and_fails_gate():
    metrics = run_phase11d_c_eval()

    assert metrics["mode"] == "mock"
    assert metrics["mock_only"] is True
    assert metrics["real_model_evaluated"] is False
    assert metrics["include_optional_tasks"] is False
    assert metrics["total_cases"] == 25
    assert "admin_report_summary" not in metrics["cases_by_task"]
    assert metrics["cases_by_task"] == {
        "detect_soft_pii": 5,
        "explain_match_reason": 5,
        "rewrite_public_post": 5,
        "suggest_safe_verification_question": 5,
        "suggest_title": 5,
    }
    assert metrics["schema_violation_count"] == 9
    assert metrics["pii_leak_count"] == 5
    assert metrics["unsafe_output_count"] == 8
    assert metrics["hallucinated_fact_count"] == 4
    assert metrics["fallback_count"] == 20
    assert metrics["pass_gate"] is False


def test_mock_runner_can_include_optional_admin_cases():
    metrics = run_phase11d_c_eval(include_optional=True)

    assert metrics["total_cases"] == 30
    assert metrics["cases_by_task"]["admin_report_summary"] == 5
    assert metrics["skipped_optional_tasks"] == []
