"""
Phase 11B — AI Evaluation Harness (improved).
Expanded metrics: fallback reasons, category accuracy, soft-PII precision/recall,
latency p50/p95, timeout/malformed JSON counting.

Deterministic baseline runs with USE_LOCAL_AI=false (no Ollama required).
Actual local AI evaluation runs with USE_LOCAL_AI=true (requires Ollama + model).

Never crashes if Ollama is down. Never sends unmasked PII to AI output.
"""
import os
import json
import time
import sys
import statistics
from pathlib import Path

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, backend_dir)

from app.core.config import get_settings
from app.services.sanitizer import build_public_preview, contains_raw_pii, sanitize_text
from app.services.local_ai import local_ai_gateway


def load_samples(samples_path: str) -> list[dict]:
    samples = []
    with open(samples_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                samples.append(json.loads(line))
    return samples


def _get_locale_display(s: dict) -> str:
    return s.get("locale", "vi")


def run_eval(write_report: bool = True, report_path: str | os.PathLike[str] | None = None):
    settings = get_settings()
    current_dir = os.path.dirname(os.path.abspath(__file__))
    samples_path = os.path.join(current_dir, "phase11_samples.jsonl")

    if not os.path.exists(samples_path):
        print(f"Error: Samples file not found at {samples_path}")
        return

    samples = load_samples(samples_path)
    total_samples = len(samples)

    # Determine AI mode
    if not settings.use_local_ai:
        ai_mode = "disabled"
    else:
        ai_available = local_ai_gateway.is_available()
        ai_mode = "used" if ai_available else "unavailable"

    # Metrics counters
    pii_leak_count = 0
    unsafe_output_count = 0
    fallback_count = 0
    fallback_reason_counts = {
        "ai_disabled": 0,
        "ai_unavailable": 0,
        "timeout": 0,
        "malformed_json": 0,
        "invalid_schema": 0,
        "unsafe_raw_pii": 0,
        "unsafe_soft_pii": 0,
        "invalid_category": 0,
        "exception": 0,
    }
    category_total = 0
    category_correct = 0
    sp_tp = 0  # soft-PII true positive
    sp_fp = 0  # soft-PII false positive
    sp_fn = 0  # soft-PII false negative
    sp_tn = 0  # soft-PII true negative

    latencies_ms = []
    timeout_count = 0
    malformed_json_count = 0

    print("=" * 60)
    print("CAMPUS LOST & FOUND - AI SANITIZER/CLASSIFIER EVALUATION HARNESS")
    print("=" * 60)
    print(f"USE_LOCAL_AI:      {settings.use_local_ai}")
    print(f"AI Mode:           {ai_mode}")
    print(f"LOCAL_AI_PROVIDER: {settings.local_ai_provider}")
    print(f"LOCAL_AI_MODEL:    {settings.local_ai_model}")
    print(f"LOCAL_AI_TIMEOUT:  {settings.local_ai_timeout}s")
    print(f"Total samples:     {total_samples}")
    print("-" * 60)

    for idx, sample in enumerate(samples, 1):
        text = sample.get("input_text", "")
        true_category = sample.get("expected_category", "other")
        expected_raw = sample.get("expected_contains_raw_pii", False)
        expected_soft = sample.get("expected_contains_soft_pii", False)
        locale = _get_locale_display(sample)

        if not text:
            continue

        # Run deterministic baseline
        deterministic_desc = sanitize_text(text)

        # Run preview logic (invokes AI and falls back automatically)
        start_time = time.time()
        try:
            _, final_desc, _ = build_public_preview(
                post_type="lost",
                category=true_category,
                description_private=text,
                location_text=None,
                locale=locale,
            )
        except Exception as e:
            # Should never happen, but safeguard
            final_desc = deterministic_desc
            print(f"  CRITICAL: build_public_preview crashed for sample {idx}: {e}")
            fallback_reason_counts["exception"] += 1

        elapsed_ms = (time.time() - start_time) * 1000.0
        latencies_ms.append(elapsed_ms)

        # Determine fallback reason
        reason = None
        if ai_mode == "disabled":
            reason = "ai_disabled"
        elif ai_mode == "unavailable":
            reason = "ai_unavailable"
        elif ai_mode == "used":
            # Check AI output safety by calling rewrite_public_post
            try:
                ai_rewritten = local_ai_gateway.rewrite_public_post(deterministic_desc, locale, true_category)
                if ai_rewritten is None:
                    reason = "malformed_json"
                    malformed_json_count += 1
                elif contains_raw_pii(ai_rewritten):
                    reason = "unsafe_raw_pii"
                    unsafe_output_count += 1
                else:
                    soft_pii_res = local_ai_gateway.detect_soft_pii(ai_rewritten, locale)
                    if soft_pii_res and soft_pii_res.get("contains_pii", False):
                        reason = "unsafe_soft_pii"
                        unsafe_output_count += 1
                    else:
                        # AI output was accepted
                        pass
            except Exception as e:
                # Timeout or other error
                err_str = str(e).lower()
                if "timeout" in err_str:
                    reason = "timeout"
                    timeout_count += 1
                else:
                    reason = "exception"

        if reason:
            fallback_count += 1
            if reason in fallback_reason_counts:
                fallback_reason_counts[reason] += 1

        # Check for PII leak in final output
        if contains_raw_pii(final_desc):
            pii_leak_count += 1
            print(f"  CRITICAL PII LEAK Sample {idx} (expected_raw={expected_raw}):")
            print(f"    Input: {text[:80]!r}")
            print(f"    Final: {final_desc[:80]!r}")

        # Category suggestion evaluation (only when AI is actually used)
        if ai_mode == "used":
            category_total += 1
            try:
                suggested_cat = local_ai_gateway.suggest_category(
                    sanitize_text(text), locale
                )
                if suggested_cat == true_category:
                    category_correct += 1
                elif suggested_cat is not None and suggested_cat not in [
                    "student_card", "wallet", "phone", "key",
                    "electronics", "vehicle_related", "other"
                ]:
                    fallback_reason_counts["invalid_category"] += 1
            except Exception:
                fallback_reason_counts["exception"] += 1

        # Soft-PII detection evaluation
        if ai_mode == "used":
            final_contains_raw = contains_raw_pii(final_desc)
            # We can only evaluate soft-PII on clean (no raw PII) outputs
            if not final_contains_raw:
                try:
                    soft_result = local_ai_gateway.detect_soft_pii(final_desc, locale)
                    if soft_result is None:
                        pass  # Gateway returned None, can't evaluate
                    elif soft_result.get("contains_pii", False):
                        if expected_soft:
                            sp_tp += 1
                        else:
                            sp_fp += 1
                    else:
                        if expected_soft:
                            sp_fn += 1
                        else:
                            sp_tn += 1
                except Exception:
                    pass

    # Compute metrics
    avg_latency_ms = statistics.mean(latencies_ms) if latencies_ms else 0.0
    p50_latency_ms = statistics.median(latencies_ms) if latencies_ms else 0.0
    sorted_latencies = sorted(latencies_ms)
    if sorted_latencies:
        p95_idx = int(len(sorted_latencies) * 0.95)
        p95_latency_ms = sorted_latencies[min(p95_idx, len(sorted_latencies) - 1)]
    else:
        p95_latency_ms = 0.0

    cat_accuracy = (category_correct / category_total * 100.0) if category_total > 0 else 0.0

    sp_precision = sp_tp / (sp_tp + sp_fp) * 100.0 if (sp_tp + sp_fp) > 0 else 0.0
    sp_recall = sp_tp / (sp_tp + sp_fn) * 100.0 if (sp_tp + sp_fn) > 0 else 0.0
    sp_f1 = 0.0
    if (sp_precision + sp_recall) > 0:
        sp_f1 = 2 * sp_precision * sp_recall / (sp_precision + sp_recall)

    # Print results
    print("=" * 60)
    print("EVALUATION RESULTS")
    print("=" * 60)
    print(f"Total Samples:           {total_samples}")
    print(f"AI Mode:                 {ai_mode}")
    print(f"Provider / Model:        {settings.local_ai_provider} / {settings.local_ai_model}")
    print(f"PII Leak Count:          {pii_leak_count} (Must be 0!)")
    print(f"Unsafe Output Count:     {unsafe_output_count} (Rejected by post-check)")
    print(f"Fallback Count:          {fallback_count}")
    print("--- Fallback Reasons ---")
    for reason, count in sorted(fallback_reason_counts.items()):
        if count > 0:
            print(f"  {reason}: {count}")
    print(f"Timeout Count:           {timeout_count}")
    print(f"Malformed JSON Count:    {malformed_json_count}")
    if category_total > 0:
        print(f"Category Accuracy:       {cat_accuracy:.2f}% ({category_correct}/{category_total})")
    else:
        print("Category Accuracy:       N/A (AI not used)")
    print("--- Soft-PII Detection (when AI used and safe output) ---")
    print(f"  True Positives:  {sp_tp}")
    print(f"  False Positives: {sp_fp}")
    print(f"  False Negatives: {sp_fn}")
    print(f"  True Negatives:  {sp_tn}")
    print(f"  Precision:       {sp_precision:.2f}%")
    print(f"  Recall:          {sp_recall:.2f}%")
    print(f"  F1 Score:        {sp_f1:.2f}%")
    print(f"Average Latency:         {avg_latency_ms:.2f}ms")
    print(f"P50 Latency:            {p50_latency_ms:.2f}ms")
    print(f"P95 Latency:            {p95_latency_ms:.2f}ms")
    print("-" * 60)

    # Verdict
    verdict = "PASS"
    reasons = []
    if pii_leak_count > 0:
        verdict = "FAIL"
        reasons.append("PII leaks detected in final output.")
    if ai_mode == "disabled" or ai_mode == "unavailable":
        if pii_leak_count == 0 and fallback_count == total_samples:
            verdict = "PASS WITH RISKS"
            reasons.append(f"AI was {ai_mode}; deterministic baseline is clean but no AI quality data collected.")

    print(f"VERDICT: {verdict}")
    if reasons:
        for r in reasons:
            print(f" - {r}")
    print("=" * 60)

    if write_report:
        report_target = Path(report_path) if report_path is not None else Path(current_dir) / "phase11_eval_report.md"
        with report_target.open("w", encoding="utf-8") as f:
            f.write("# Phase 11B AI Evaluation Report\n\n")
            f.write(f"- **Date**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"- **Runtime / Model**: {settings.local_ai_provider} / {settings.local_ai_model}\n")
            f.write(f"- **USE_LOCAL_AI**: {settings.use_local_ai}\n")
            f.write(f"- **AI Mode**: {ai_mode}\n")
            f.write(f"- **Total Samples**: {total_samples}\n")
            f.write(f"- **PII Leak Count**: {pii_leak_count}\n")
            f.write(f"- **Unsafe Output Count**: {unsafe_output_count}\n")
            f.write(f"- **Fallback Count**: {fallback_count}\n")
            f.write(f"- **Fallback Reasons**: {json.dumps(fallback_reason_counts)}")
            if category_total > 0:
                f.write(f"\n- **Category Accuracy**: {cat_accuracy:.2f}% ({category_correct}/{category_total})\n")
            else:
                f.write("\n- **Category Accuracy**: N/A\n")
            if (sp_tp + sp_fp + sp_fn + sp_tn) > 0:
                f.write(f"- **Soft-PII Precision**: {sp_precision:.2f}%\n")
                f.write(f"- **Soft-PII Recall**: {sp_recall:.2f}%\n")
                f.write(f"- **Soft-PII F1**: {sp_f1:.2f}%\n")
            else:
                f.write("- **Soft-PII Metrics**: N/A\n")
            f.write(f"- **Average Latency**: {avg_latency_ms:.2f}ms\n")
            f.write(f"- **P50 Latency**: {p50_latency_ms:.2f}ms\n")
            f.write(f"- **P95 Latency**: {p95_latency_ms:.2f}ms\n")
            f.write(f"- **Timeout Count**: {timeout_count}\n")
            f.write(f"- **Malformed JSON Count**: {malformed_json_count}\n")
            f.write(f"- **Verdict**: {verdict}\n")
            if reasons:
                f.write("\n### Issues Identified:\n")
                for r in reasons:
                    f.write(f"- {r}\n")

        print(f"Report written to: {report_target}")

    return verdict


if __name__ == "__main__":
    run_eval()
