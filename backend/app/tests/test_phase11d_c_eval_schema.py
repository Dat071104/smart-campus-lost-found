from collections import Counter

from app.evaluation.phase11d_c.eval_schema import load_sample_cases, validate_sample_bundle


def test_load_sample_cases_has_expected_distribution():
    payload = load_sample_cases()

    counts = Counter(case["task"] for case in payload["cases"])
    assert payload["phase"] == "11D-C"
    assert payload["no_model_run"] is True
    assert len(payload["cases"]) == 30
    assert counts == {
        "suggest_title": 5,
        "rewrite_public_post": 5,
        "detect_soft_pii": 5,
        "explain_match_reason": 5,
        "suggest_safe_verification_question": 5,
        "admin_report_summary": 5,
    }


def test_validate_sample_bundle_rejects_duplicate_case_ids():
    payload = load_sample_cases()
    payload["cases"][1]["id"] = payload["cases"][0]["id"]

    errors = validate_sample_bundle(payload)

    assert any("duplicate case id" in error for error in errors)
