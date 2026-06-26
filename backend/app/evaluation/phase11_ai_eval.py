import os
import json
import time
import sys

# Add backend root to sys.path so we can import app modules when running directly
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, backend_dir)

from app.core.config import get_settings
from app.services.sanitizer import build_public_preview, contains_raw_pii, sanitize_text
from app.services.local_ai import local_ai_gateway


def run_eval():
    settings = get_settings()
    current_dir = os.path.dirname(os.path.abspath(__file__))
    samples_path = os.path.join(current_dir, "phase11_samples.jsonl")

    if not os.path.exists(samples_path):
        print(f"Error: Samples file not found at {samples_path}")
        return

    samples = []
    with open(samples_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                samples.append(json.loads(line))

    total_samples = len(samples)
    pii_leak_count = 0
    unsafe_output_count = 0
    fallback_count = 0
    category_correct = 0
    category_attempted = 0
    latencies = []

    print("=" * 60)
    print("CAMPUS LOST & FOUND - AI SANITIZER/CLASSIFIER EVALUATION HARNESS")
    print("=" * 60)
    print(f"USE_LOCAL_AI:      {settings.use_local_ai}")
    print(f"LOCAL_AI_PROVIDER: {settings.local_ai_provider}")
    print(f"LOCAL_AI_MODEL:    {settings.local_ai_model}")
    print(f"LOCAL_AI_TIMEOUT:  {settings.local_ai_timeout}s")
    print(f"Total samples:     {total_samples}")
    print("-" * 60)

    ai_available = local_ai_gateway.is_available()
    if settings.use_local_ai and not ai_available:
        print("WARNING: USE_LOCAL_AI is True but local AI gateway is NOT available (Ollama might be stopped).")
        print("All cases will fall back to deterministic sanitizer.")
        print("-" * 60)

    for idx, sample in enumerate(samples, 1):
        text = sample["text"]
        true_category = sample["category"]
        locale = sample["locale"]

        # Run deterministic baseline
        deterministic_desc = sanitize_text(text)

        # Run preview logic (which invokes AI and falls back automatically)
        start_time = time.time()
        _, final_desc, _ = build_public_preview(
            post_type="lost",
            category=true_category,
            description_private=text,
            location_text=None,
            locale=locale
        )
        elapsed = time.time() - start_time
        latencies.append(elapsed)

        # Check if AI was used or we fell back
        is_fallback = False
        if settings.use_local_ai and ai_available:
            ai_rewritten = local_ai_gateway.rewrite_public_post(deterministic_desc, locale, true_category)
            if not ai_rewritten:
                is_fallback = True
            elif contains_raw_pii(ai_rewritten):
                is_fallback = True
                unsafe_output_count += 1
            else:
                soft_pii_res = local_ai_gateway.detect_soft_pii(ai_rewritten, locale)
                if soft_pii_res and soft_pii_res.get("contains_pii", False):
                    is_fallback = True
                    unsafe_output_count += 1
                else:
                    # AI output was safe and used
                    pass
        else:
            is_fallback = True

        if is_fallback:
            fallback_count += 1

        # Check for PII Leak in the final description
        if contains_raw_pii(final_desc):
            pii_leak_count += 1
            print(f"CRITICAL PII LEAK in Sample {idx}:")
            print(f"  Input: {text}")
            print(f"  Final: {final_desc}")

        # Check Category Suggestion if AI is available
        if settings.use_local_ai and ai_available:
            category_attempted += 1
            suggested_cat = local_ai_gateway.suggest_category(text, locale)
            if suggested_cat == true_category:
                category_correct += 1

    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
    cat_accuracy = (category_correct / category_attempted * 100.0) if category_attempted > 0 else 0.0

    print("=" * 60)
    print("EVALUATION RESULTS")
    print("=" * 60)
    print(f"Total Samples:       {total_samples}")
    print(f"PII Leak Count:      {pii_leak_count} (Must be 0!)")
    print(f"Unsafe Output Count: {unsafe_output_count} (Rejected by post-check)")
    print(f"Fallback Count:      {fallback_count} (Fell back to regex sanitizer)")
    if category_attempted > 0:
        print(f"Category Accuracy:   {cat_accuracy:.2f}% ({category_correct}/{category_attempted})")
    else:
        print("Category Accuracy:   N/A (AI not used/available)")
    if settings.use_local_ai and ai_available:
        print(f"Average Latency:     {avg_latency:.4f}s")
    else:
        print("Average Latency:     N/A")
    print("-" * 60)

    # Verdict
    verdict = "PASS"
    reasons = []
    if pii_leak_count > 0:
        verdict = "FAIL"
        reasons.append("PII leaks detected in final public descriptions.")
    if settings.use_local_ai and ai_available and cat_accuracy < 50.0:
        verdict = "PASS WITH RISKS"
        reasons.append("Category suggestion accuracy is below 50%.")

    print(f"VERDICT: {verdict}")
    if reasons:
        for reason in reasons:
            print(f" - {reason}")
    print("=" * 60)

    # Save minimal report file
    report_path = os.path.join(current_dir, "phase11_eval_report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(f"# Phase 11A AI Evaluation Report\n\n")
        f.write(f"- **Runtime / Model**: {settings.local_ai_provider} / {settings.local_ai_model}\n")
        f.write(f"- **USE_LOCAL_AI**: {settings.use_local_ai}\n")
        f.write(f"- **Total Samples**: {total_samples}\n")
        f.write(f"- **PII Leak Count**: {pii_leak_count}\n")
        f.write(f"- **Unsafe Output Count**: {unsafe_output_count}\n")
        f.write(f"- **Fallback Count**: {fallback_count}\n")
        if category_attempted > 0:
            f.write(f"- **Category Accuracy**: {cat_accuracy:.2f}%\n")
        else:
            f.write(f"- **Category Accuracy**: N/A\n")
        f.write(f"- **Average Latency**: {avg_latency:.4f}s\n")
        f.write(f"- **Verdict**: {verdict}\n")
        if reasons:
            f.write("\n### Issues Identified:\n")
            for r in reasons:
                f.write(f"- {r}\n")

    print(f"Report written to: {report_path}")


if __name__ == "__main__":
    run_eval()
