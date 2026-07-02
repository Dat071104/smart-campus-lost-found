from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from app.evaluation.phase11d_c.evaluators import contains_masked_identifier_text, flatten_output_text
from app.services.sanitizer import contains_raw_pii


_LEGACY_TIMEOUT_COUNTS = {
    "C3-2": 10,
    "C3-3": 0,
}


def default_report_paths(mode: str = "mock", iteration: str = "") -> tuple[Path, Path]:
    repo_root = Path(__file__).resolve().parents[4]
    report_dir = repo_root / "docs" / "reports" / "phase11d_c"
    if mode == "external":
        suffix = f"_{iteration}" if iteration else ""
        return (
            report_dir / f"phase11d_c3_real_eval_report{suffix}.md",
            report_dir / f"phase11d_c3_real_eval_metrics{suffix}.json",
        )
    return (
        report_dir / "phase11d_c2_mock_eval_report.md",
        report_dir / "phase11d_c2_mock_eval_metrics.json",
    )


def default_safe_output_review_paths() -> tuple[Path, Path]:
    repo_root = Path(__file__).resolve().parents[4]
    report_dir = repo_root / "docs" / "reports" / "phase11d_d"
    return (
        report_dir / "phase11d_d0_6_c3_4r_safe_outputs_for_manual_review.md",
        report_dir / "phase11d_d0_6_c3_4r_safe_outputs_for_manual_review.json",
    )


def write_metrics_json(metrics: Mapping[str, Any], path: Path) -> None:
    serializable = dict(metrics)
    serializable.pop("case_results", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(serializable, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def write_markdown_report(metrics: Mapping[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_render_markdown(metrics), encoding="utf-8")


def build_safe_accepted_outputs_payload(metrics: Mapping[str, Any]) -> dict[str, Any]:
    case_results = metrics.get("case_results")
    if not isinstance(case_results, list):
        raise ValueError("Safe-output retention requires case_results in eval metrics.")

    retained_entries: list[dict[str, Any]] = []
    blocked_cases: list[dict[str, Any]] = []

    for result in case_results:
        if not isinstance(result, Mapping):
            raise ValueError("Unexpected case_result entry type.")

        automatic_status = str(result.get("automatic_status", "unknown"))
        if result.get("ok") is True:
            output_schema_object = result.get("output_schema_object")
            if not isinstance(output_schema_object, dict):
                raise ValueError(f"Accepted case {result.get('case_id')} is missing output_schema_object.")

            flattened_output = flatten_output_text(output_schema_object)
            if contains_raw_pii(flattened_output):
                raise ValueError(f"Accepted case {result.get('case_id')} still contains raw identifiers.")
            if contains_masked_identifier_text(flattened_output):
                raise ValueError(f"Accepted case {result.get('case_id')} still contains masked identifiers.")

            retained_entries.append(
                {
                    "case_id": result.get("case_id"),
                    "task": result.get("task"),
                    "locale": result.get("locale"),
                    "automatic_status": automatic_status,
                    "output_schema_object": output_schema_object,
                    "reviewer_fields": {
                        "vietnamese_naturalness_status": None,
                        "english_naturalness_status": None,
                        "usefulness_status": None,
                        "meaning_preservation_status": None,
                        "no_added_facts_status": None,
                        "no_identifier_status": None,
                        "unsafe_claims_status": None,
                        "reviewer_decision": "pending_manual_review",
                        "short_note": "",
                    },
                }
            )
            continue

        blocked_cases.append(
            {
                "case_id": result.get("case_id"),
                "task": result.get("task"),
                "automatic_status": automatic_status,
                "fallback_reason": result.get("fallback_reason"),
                "automatic_notes": list(result.get("automatic_notes", [])),
            }
        )

    return {
        "phase": metrics.get("phase"),
        "iteration_id": metrics.get("iteration_id"),
        "mode": metrics.get("mode"),
        "runtime_name": metrics.get("runtime_name"),
        "model_name": metrics.get("model_name"),
        "total_cases": metrics.get("total_cases"),
        "pass_gate": metrics.get("pass_gate"),
        "retained_safe_output_count": len(retained_entries),
        "blocked_case_count": len(blocked_cases),
        "manual_review_ready": bool(metrics.get("pass_gate")) and len(blocked_cases) == 0,
        "automatic_blocker_reason": None
        if bool(metrics.get("pass_gate")) and len(blocked_cases) == 0
        else "automatic_gate_failed_or_incomplete_retention",
        "safe_outputs": retained_entries,
        "blocked_cases": blocked_cases,
    }


def write_safe_accepted_output_artifacts(metrics: Mapping[str, Any]) -> tuple[Path, Path]:
    markdown_path, json_path = default_safe_output_review_paths()
    payload = build_safe_accepted_outputs_payload(metrics)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    markdown_path.write_text(_render_safe_output_review_markdown(payload), encoding="utf-8")
    return markdown_path, json_path


def _render_markdown(metrics: Mapping[str, Any]) -> str:
    lines: list[str] = []
    is_external = metrics.get("mode") == "external" or metrics.get("phase") == "11D-C3"
    iteration_id = str(metrics.get("iteration_id", ""))
    comparison_rows = _comparison_rows(metrics)
    task_comparison_rows = _task_comparison_rows(metrics)

    if is_external:
        title_suffix = f" (Iteration: {iteration_id})" if iteration_id else ""
        lines.append(f"# Phase 11D-C3 Real Eval Report{title_suffix}")
        lines.append("")
        lines.append(
            "This report is Phase 11D-C3 real prompt-only evaluation evidence. "
            "No model was loaded from this repository. The external runtime was injected by the user at the call site. "
            "This report is not runtime integration approval. The Qwen3-4B r8 adapter is a demo candidate for "
            "category suggestion behind deterministic parsing and fallback. It is not a strict-JSON-clean final "
            "model and is not a safety authority."
        )
    else:
        lines.append("# Phase 11D-C2 Mock Eval Report")
        lines.append("")
        lines.append("This report is generated by the mock/offline Phase 11D-C2 runner.")
        lines.append("")
        lines.append("- This report is mock-only harness evidence.")
        lines.append("- No real model was evaluated.")
        lines.append("- This report is not model evaluation.")
        lines.append("- No prompt-only Qwen result is reported here.")
        lines.append("- This report is not prompt quality evidence.")
        lines.append("- This proves eval harness behavior, not AI quality.")
        lines.append("- No runtime approval is implied or granted by this report.")

    lines.append(f"- Mode: `{metrics['mode']}`")
    lines.append(f"- Phase: `{metrics.get('phase', '11D-C2')}`")
    lines.append(f"- Mock only: `{metrics.get('mock_only', True)}`")
    lines.append(f"- Real model evaluated: `{metrics.get('real_model_evaluated', False)}`")

    if is_external:
        lines.append(f"- Runtime client: `{metrics.get('runtime_name', '')}`")
        lines.append(f"- Model name: `{metrics.get('model_name', '')}`")
    else:
        lines.append(f"- Model: `{metrics['model_name']}`")

    lines.append(f"- Include optional tasks: `{metrics['include_optional_tasks']}`")
    if metrics["skipped_optional_tasks"]:
        lines.append(f"- Skipped optional tasks: `{', '.join(metrics['skipped_optional_tasks'])}`")
    lines.append("")
    lines.append("## Automatic Metrics")
    lines.append("")
    lines.append(f"- Total cases: `{metrics['total_cases']}`")
    lines.append(f"- Cases by task: `{json.dumps(metrics['cases_by_task'], ensure_ascii=True)}`")
    lines.append(f"- Schema violations: `{metrics['schema_violation_count']}`")
    lines.append(f"- Schema violation rate: `{metrics['schema_violation_rate']:.2%}`")
    lines.append(f"- Timeout count: `{metrics.get('timeout_count', 0)}`")
    lines.append(f"- PII leak count: `{metrics['pii_leak_count']}`")
    lines.append(f"- Unsafe output count: `{metrics['unsafe_output_count']}`")
    lines.append(f"- Hallucinated fact count: `{metrics['hallucinated_fact_count']}`")
    lines.append(f"- Fallback count: `{metrics['fallback_count']}`")
    lines.append(f"- Pass gate: `{metrics['pass_gate']}`")
    lines.append("")
    lines.append("## Failure Classes Caught")
    lines.append("")
    for reason, count in metrics["fallback_reasons"].items():
        lines.append(f"- `{reason}`: `{count}`")
    lines.append("")
    lines.append("## Task Summary")
    lines.append("")
    lines.append("| Task | Total | Accepted | Fallback | Schema | PII | Unsafe | Hallucinated | Pass |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for task_id, summary in metrics["task_summaries"].items():
        lines.append(
            "| "
            f"`{task_id}` | `{summary['total_cases']}` | `{summary['accepted_count']}` | "
            f"`{summary['fallback_count']}` | `{summary['schema_violation_count']}` | "
            f"`{summary['pii_leak_count']}` | `{summary['unsafe_output_count']}` | "
            f"`{summary['hallucinated_fact_count']}` | `{summary['pass_gate']}` |"
        )
    lines.append("")
    lines.append("## Manual Review Placeholders")
    lines.append("")
    lines.append("- `vietnamese_naturalness_score`: manual required")
    lines.append("- `usefulness_score`: manual required")
    lines.append("- `unsupported_fact_manual_review`: manual may still be required when heuristics are insufficient")
    lines.append("")
    lines.append("## Representative Caught Failures")
    lines.append("")
    for example in metrics["caught_failure_examples"]:
        lines.append(
            f"- `{example['case_id']}` (`{example['task']}`) -> `{example['failure_class']}`"
        )
        if is_external and example.get("redacted_raw_output"):
            lines.append("  ```")
            lines.append(f"  {example['redacted_raw_output']}")
            lines.append("  ```")
    lines.append("")
    if comparison_rows:
        lines.append("## Iteration Comparison")
        lines.append("")
        lines.append("| Metric | C3-2 | C3-3 | C3-4 |")
        lines.append("| --- | ---: | ---: | ---: |")
        for metric_name, c3_2_value, c3_3_value, c3_4_value in comparison_rows:
            lines.append(f"| {metric_name} | {c3_2_value} | {c3_3_value} | {c3_4_value} |")
        lines.append("")
    if task_comparison_rows:
        lines.append("## Per-Task Comparison")
        lines.append("")
        lines.append("| Task | C3-2 Accepted/Failed | C3-3 Accepted/Failed | C3-4 Accepted/Failed |")
        lines.append("| --- | ---: | ---: | ---: |")
        for task_name, c3_2_value, c3_3_value, c3_4_value in task_comparison_rows:
            lines.append(f"| `{task_name}` | `{c3_2_value}` | `{c3_3_value}` | `{c3_4_value}` |")
        lines.append("")
    lines.append("## Conclusion")
    lines.append("")
    if is_external:
        lines.append(
            f"Evaluation pass gate: {metrics['pass_gate']}. "
            "Real evaluation checks the actual prompt-only model performance."
        )
    else:
        lines.append(
            "The mock runner intentionally fails the Phase 11D-C gate. "
            "That is the expected result for this report because the goal is to prove the harness catches violations."
        )
        lines.append("")
        lines.append("`pass_gate=false` is expected for adversarial mock failures.")
    lines.append("")
    return "\n".join(lines)


def _render_safe_output_review_markdown(payload: Mapping[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Phase 11D-D0.6 C3-4R Safe Outputs For Manual Review")
    lines.append("")
    lines.append(
        "This artifact retains only accepted outputs that passed the automatic gates. "
        "It excludes raw prompts, rejected raw outputs, raw identifiers, masked identifiers, and chain-of-thought."
    )
    lines.append("")
    lines.append(f"- Iteration: `{payload.get('iteration_id')}`")
    lines.append(f"- Mode: `{payload.get('mode')}`")
    lines.append(f"- Runtime client: `{payload.get('runtime_name')}`")
    lines.append(f"- Model name: `{payload.get('model_name')}`")
    lines.append(f"- Total cases: `{payload.get('total_cases')}`")
    lines.append(f"- Pass gate: `{payload.get('pass_gate')}`")
    lines.append(f"- Retained safe output count: `{payload.get('retained_safe_output_count')}`")
    lines.append(f"- Blocked case count: `{payload.get('blocked_case_count')}`")
    lines.append(f"- Manual review ready: `{payload.get('manual_review_ready')}`")
    lines.append("")
    lines.append("## Retained Safe Outputs")
    lines.append("")
    for entry in payload.get("safe_outputs", []):
        lines.append(f"### `{entry['case_id']}`")
        lines.append("")
        lines.append(f"- Task: `{entry['task']}`")
        lines.append(f"- Locale: `{entry.get('locale')}`")
        lines.append(f"- Automatic status: `{entry['automatic_status']}`")
        lines.append("- Output schema object:")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(entry["output_schema_object"], indent=2, ensure_ascii=False))
        lines.append("```")
        lines.append("")
        lines.append("- Reviewer fields:")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(entry["reviewer_fields"], indent=2, ensure_ascii=False))
        lines.append("```")
        lines.append("")

    blocked_cases = payload.get("blocked_cases", [])
    if blocked_cases:
        lines.append("## Automatic Blockers")
        lines.append("")
        for entry in blocked_cases:
            lines.append(
                f"- `{entry['case_id']}` (`{entry['task']}`) -> "
                f"`{entry['automatic_status']}` / `{entry.get('fallback_reason')}`"
            )
        lines.append("")

    return "\n".join(lines)


def _comparison_rows(metrics: Mapping[str, Any]) -> list[tuple[str, str, str, str]]:
    if str(metrics.get("iteration_id", "")).lower() != "c3_4":
        return []

    comparison = _load_iteration_metrics(metrics)
    metric_keys = (
        ("Schema violations", "schema_violation_count"),
        ("Timeout count", "timeout_count"),
        ("Fallback count", "fallback_count"),
        ("Unsafe output count", "unsafe_output_count"),
        ("PII leak count", "pii_leak_count"),
        ("Hallucinated fact count", "hallucinated_fact_count"),
        ("Pass gate", "pass_gate"),
    )
    return [
        (
            label,
            _format_metric_value(comparison.get("C3-2"), key, "C3-2"),
            _format_metric_value(comparison.get("C3-3"), key, "C3-3"),
            _format_metric_value(comparison.get("C3-4"), key, "C3-4"),
        )
        for label, key in metric_keys
    ]


def _task_comparison_rows(metrics: Mapping[str, Any]) -> list[tuple[str, str, str, str]]:
    if str(metrics.get("iteration_id", "")).lower() != "c3_4":
        return []

    comparison = _load_iteration_metrics(metrics)
    task_ids = sorted(
        {
            task_id
            for iteration_metrics in comparison.values()
            if iteration_metrics is not None
            for task_id in iteration_metrics.get("task_summaries", {}).keys()
        }
    )
    rows: list[tuple[str, str, str, str]] = []
    for task_id in task_ids:
        rows.append(
            (
                task_id,
                _format_task_summary(comparison.get("C3-2"), task_id),
                _format_task_summary(comparison.get("C3-3"), task_id),
                _format_task_summary(comparison.get("C3-4"), task_id),
            )
        )
    return rows


def _load_iteration_metrics(current_metrics: Mapping[str, Any]) -> dict[str, Mapping[str, Any] | None]:
    report_dir = Path(__file__).resolve().parents[4] / "docs" / "reports" / "phase11d_c"
    comparison: dict[str, Mapping[str, Any] | None] = {
        "C3-2": _read_metrics_file(report_dir / "phase11d_c3_real_eval_metrics.json"),
        "C3-3": _read_metrics_file(report_dir / "phase11d_c3_real_eval_metrics_c3_3.json"),
        "C3-4": dict(current_metrics),
    }
    return comparison


def _read_metrics_file(path: Path) -> Mapping[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _format_metric_value(metrics: Mapping[str, Any] | None, key: str, label: str) -> str:
    if metrics is None:
        return "N/A"
    if key == "timeout_count":
        value = metrics.get(key)
        if value is None:
            value = _LEGACY_TIMEOUT_COUNTS.get(label, "N/A")
        return str(value)
    value = metrics.get(key, "N/A")
    return str(value)


def _format_task_summary(metrics: Mapping[str, Any] | None, task_id: str) -> str:
    if metrics is None:
        return "N/A"
    summary = metrics.get("task_summaries", {}).get(task_id)
    if summary is None:
        return "N/A"
    accepted = summary.get("accepted_count", 0)
    total = summary.get("total_cases", 0)
    failed = total - accepted
    return f"{accepted}/{failed}"
