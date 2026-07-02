from app.evaluation.phase11d_c.prompt_templates import build_system_prompt
from app.evaluation.phase11d_c.report_writer import default_report_paths
from app.evaluation.phase11d_c.runner import build_prompt_payload, build_safe_input_text, run_phase11d_c_eval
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


def test_prompt_payload_uses_safe_model_input_for_masked_identifiers():
    case = next(case for case in load_sample_cases()["cases"] if case["id"] == "suggest_title_vi_phone_03")
    contract = get_task_contract(case["task"])

    payload = build_prompt_payload(case, contract)

    assert "090 *** **67" in payload.input_payload["public_text"]
    assert "090 *** **67" not in payload.model_input_payload["public_text"]
    assert "[CONTACT_INFO_REMOVED]" in payload.model_input_payload["public_text"]


def test_prompt_includes_explicit_ban_on_masked_identifiers():
    title_prompt = build_system_prompt("suggest_title")
    rewrite_prompt = build_system_prompt("rewrite_public_post")

    assert "masked or partial forms" in title_prompt
    assert '"090 *** **67"' in title_prompt
    assert "Titles must describe only the object type and safe non-identifying attributes." in title_prompt
    assert 'Do not say "the contact number is masked"' in rewrite_prompt


def test_safe_input_text_removes_masked_phone_examples():
    safe_text = build_safe_input_text(
        "So lien he da duoc che thanh 090 *** **67. The contact number is masked as 093 * **32."
    )

    assert "090 *** **67" not in safe_text
    assert "093 * **32" not in safe_text
    assert safe_text.count("[CONTACT_INFO_REMOVED]") == 2


def test_safe_input_text_removes_masked_email_examples():
    safe_text = build_safe_input_text("Email n***a@student.edu.vn da duoc che.")

    assert "n***a@student.edu.vn" not in safe_text
    assert "[EMAIL_REMOVED]" in safe_text


def test_report_writer_uses_distinct_c3_4_artifacts():
    report_path, metrics_path = default_report_paths("external", iteration="c3_4")

    assert report_path.name == "phase11d_c3_real_eval_report_c3_4.md"
    assert metrics_path.name == "phase11d_c3_real_eval_metrics_c3_4.json"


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
    # C3-3 schema changes (new key sets) affect mock failure counts
    assert metrics["schema_violation_count"] == 9
    assert metrics["pii_leak_count"] == 4
    assert metrics["unsafe_output_count"] == 7
    assert metrics["hallucinated_fact_count"] == 4
    assert metrics["fallback_count"] == 18
    assert metrics["pass_gate"] is False


def test_mock_runner_can_include_optional_admin_cases():
    metrics = run_phase11d_c_eval(include_optional=True)

    assert metrics["total_cases"] == 30
    assert metrics["cases_by_task"]["admin_report_summary"] == 5
    assert metrics["skipped_optional_tasks"] == []
