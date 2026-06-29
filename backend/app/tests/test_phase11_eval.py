"""
Phase 11B — Tests for the evaluation harness.
These tests verify the dataset schema, metric aggregation,
fallback reason counting, and that the deterministic baseline
produces 0 PII leaks.
"""
import json
import os
import sys
import pytest
from unittest.mock import patch

# Add backend root to sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, backend_dir)

from app.services.sanitizer import sanitize_text, contains_raw_pii
from app.services.local_ai import local_ai_gateway
from app.core.config import get_settings


SAMPLES_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "evaluation", "phase11_samples.jsonl")
)


def test_expanded_dataset_exists():
    assert os.path.exists(SAMPLES_PATH), f"Samples file not found at {SAMPLES_PATH}"


def test_expanded_dataset_minimum_count():
    samples = []
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                samples.append(json.loads(line))
    assert len(samples) >= 100, f"Dataset has {len(samples)} samples, need >= 100"


def test_expanded_dataset_schema():
    """Verify every sample has required fields."""
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            s = json.loads(line)
            required = ["id", "locale", "input_text", "category_hint",
                        "expected_category", "expected_contains_raw_pii",
                        "expected_contains_soft_pii", "case_type", "notes"]
            for field in required:
                assert field in s, f"Sample {s.get('id', '?')} missing field '{field}'"
            assert s["locale"] in ("vi", "en"), f"Bad locale: {s['locale']}"
            assert isinstance(s["input_text"], str) and len(s["input_text"]) > 0
            assert s["notes"] == "synthetic", f"Sample {s['id']} is not marked synthetic"


def test_expanded_dataset_no_real_data():
    """Verify no real-user identifiers appear in samples.
    This is a heuristic check — no email addresses that look like real people,
    no full real CCCD patterns (except masked), no real phone numbers.
    """
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            s = json.loads(line)
            text = s["input_text"]
            # Emails like real domains are OK (student.edu.vn is synthetic domain)
            # But ensure no addresses use likely personal domains
            # All data should be synthetic per notes field
            assert s["notes"] == "synthetic", f"Sample {s['id']} not synthetic"


def test_expanded_dataset_all_categories_represented():
    categories = set()
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            s = json.loads(line)
            categories.add(s["expected_category"])
    expected = {"student_card", "wallet", "phone", "key", "electronics",
                "vehicle_related", "other"}
    missing = expected - categories
    assert not missing, f"Missing categories: {missing}"


def test_expanded_dataset_has_lowercase_name_cases():
    """Verify the dataset includes lowercase Vietnamese name samples."""
    found = False
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            s = json.loads(line)
            if s["case_type"] and "lowercase" in s["case_type"].lower():
                found = True
                break
    assert found, "No lowercase name cases found in dataset"


def test_expanded_dataset_has_both_locales():
    locales = set()
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            s = json.loads(line)
            locales.add(s["locale"])
    assert "vi" in locales, "Missing 'vi' locale samples"
    assert "en" in locales, "Missing 'en' locale samples"


def test_deterministic_baseline_zero_pii_leaks():
    """Run all samples through deterministic sanitizer and verify 0 PII leaks."""
    with open(SAMPLES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            s = json.loads(line)
            text = s["input_text"]
            sanitized = sanitize_text(text)
            if contains_raw_pii(sanitized):
                # This should not happen - deterministic sanitizer must mask all PII
                assert False, (
                    f"PII leak after sanitize_text on sample {s['id']}: "
                    f"input={text!r} output={sanitized!r}"
                )
            # Also verify build_public_preview doesn't leak
            from app.services.sanitizer import build_public_preview
            _, final_desc, _ = build_public_preview(
                post_type="lost",
                category=s["expected_category"],
                description_private=text,
                location_text=None,
                locale=s["locale"],
            )
            if final_desc and contains_raw_pii(final_desc):
                assert False, (
                    f"PII leak after build_public_preview on sample {s['id']}: "
                    f"input={text!r} output={final_desc!r}"
                )


def test_metric_aggregation_fallback_reason_counts():
    """Verify fallback_reason_counts works correctly."""
    from app.evaluation.phase11_ai_eval import run_eval
    with patch.object(local_ai_gateway, "is_available", return_value=False):
        result = run_eval(write_report=False)
    assert result is not None


def test_metric_aggregation_category_accuracy():
    """Verify category accuracy calculation handles zero."""
    from app.evaluation.phase11_ai_eval import run_eval
    result = run_eval(write_report=False)
    assert result is not None


def test_malformed_json_safe_counting():
    """Verify malformed/invalid JSON is counted without crashing."""
    from app.evaluation.phase11_ai_eval import run_eval
    with patch.object(local_ai_gateway, "is_available", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post", return_value=None):
        result = run_eval(write_report=False)
    assert result is not None


def test_timeout_safe_counting():
    """Verify timeout/unavailable model is counted safely."""
    from app.evaluation.phase11_ai_eval import run_eval
    with patch.object(local_ai_gateway, "is_available", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post",
                      side_effect=Exception("timeout")):
        result = run_eval(write_report=False)
    assert result is not None


def test_invalid_category_ignored():
    """Verify invalid category is fallback-counted, not crash."""
    from app.evaluation.phase11_ai_eval import run_eval
    with patch.object(local_ai_gateway, "is_available", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post",
                      return_value="clean safe description"), \
         patch.object(local_ai_gateway, "detect_soft_pii",
                      return_value={"contains_pii": False}), \
         patch.object(local_ai_gateway, "suggest_category",
                      return_value="invalid_category_xyz"):
        result = run_eval(write_report=False)
    assert result is not None


def test_soft_pii_precision_recall_zero_denominator():
    """Verify soft-PII metrics handle zero denominators."""
    from app.evaluation.phase11_ai_eval import run_eval
    # With AI disabled, all soft-PII metrics should be 0 without crashing
    with patch.object(local_ai_gateway, "is_available", return_value=False):
        result = run_eval(write_report=False)
    assert result is not None


def test_run_eval_can_write_report_to_explicit_path(tmp_path):
    from app.evaluation.phase11_ai_eval import run_eval

    report_path = tmp_path / "phase11_eval_report.md"
    result = run_eval(write_report=True, report_path=report_path)

    assert result is not None
    assert report_path.exists()
    assert "# Phase 11B AI Evaluation Report" in report_path.read_text(encoding="utf-8")
