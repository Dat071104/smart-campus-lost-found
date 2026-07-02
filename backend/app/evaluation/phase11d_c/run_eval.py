from __future__ import annotations

import argparse
import os
import sys
from typing import Sequence

from app.evaluation.phase11d_c.report_writer import (
    default_report_paths,
    write_markdown_report,
    write_metrics_json,
    write_safe_accepted_output_artifacts,
)
from app.evaluation.phase11d_c.runner import run_phase11d_c_eval
from app.evaluation.phase11d_c.external_client import OllamaHTTPAssistClient


def main(argv: Sequence[str] | None = None) -> int:
    # Explicitly refuse --model-path / --adapter-path parameters early
    args_list = argv if argv is not None else sys.argv[1:]
    for arg in args_list:
        if "--model-path" in arg or "--adapter-path" in arg:
            raise ValueError("CLI explicitly refuses --model-path and --adapter-path parameters.")

    parser = argparse.ArgumentParser(description="Run the Phase 11D-C mock/offline or external evaluation runner.")
    parser.add_argument(
        "--mode",
        choices=("mock", "external"),
        default="mock",
        help="Evaluation runtime mode. 'mock' is the default-supported mode.",
    )
    parser.add_argument(
        "--include-optional",
        action="store_true",
        help="Include optional eval-only tasks such as admin_report_summary.",
    )
    parser.add_argument(
        "--limit-priority",
        action="store_true",
        help="Limit evaluation tasks to suggest_title, rewrite_public_post, and detect_soft_pii.",
    )
    parser.add_argument(
        "--endpoint",
        help="External runtime HTTP endpoint (for external mode).",
    )
    parser.add_argument(
        "--model",
        help="External runtime model name (for external mode).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Per-request timeout in seconds for external mode (default: 120).",
    )
    parser.add_argument(
        "--iteration",
        default="",
        help="Iteration identifier (e.g. c3_3) for producing distinct report artifacts.",
    )
    parser.add_argument(
        "--retain-safe-accepted-outputs",
        action="store_true",
        help="Write D0.6 manual-review artifacts containing accepted safe outputs only.",
    )
    args = parser.parse_args(argv)

    # Validate --model-path / --adapter-path refused (already done above)
    client = None
    if args.mode == "external":
        endpoint = args.endpoint or os.environ.get("EXTERNAL_AI_ENDPOINT")
        model_name = args.model or os.environ.get("EXTERNAL_AI_MODEL")
        if not endpoint or not model_name:
            raise SystemExit(
                "Error: External mode requires both endpoint and model name. "
                "Specify them via --endpoint and --model CLI arguments, "
                "or EXTERNAL_AI_ENDPOINT and EXTERNAL_AI_MODEL environment variables."
            )
        client = OllamaHTTPAssistClient(endpoint=endpoint, model=model_name, timeout_seconds=args.timeout)

    tasks = None
    if args.limit_priority:
        tasks = ["suggest_title", "rewrite_public_post", "detect_soft_pii"]

    metrics = run_phase11d_c_eval(
        mode=args.mode,
        include_optional=args.include_optional,
        model=client,
        tasks=tasks,
    )

    # Record iteration identifier in metrics if provided
    if args.iteration:
        metrics["iteration_id"] = args.iteration

    report_path, metrics_path = default_report_paths(args.mode, iteration=args.iteration)
    write_markdown_report(metrics, report_path)
    write_metrics_json(metrics, metrics_path)
    safe_markdown_path = None
    safe_json_path = None
    if args.retain_safe_accepted_outputs:
        safe_markdown_path, safe_json_path = write_safe_accepted_output_artifacts(metrics)

    phase_label = metrics.get("phase", "11D-C2")
    iteration_tag = f" (iteration: {args.iteration})" if args.iteration else ""
    print(f"Phase {phase_label}{iteration_tag} eval runner completed in {args.mode} mode.")
    print(f"Report path: {report_path}")
    print(f"Metrics path: {metrics_path}")
    if safe_markdown_path is not None and safe_json_path is not None:
        print(f"Safe review markdown path: {safe_markdown_path}")
        print(f"Safe review JSON path: {safe_json_path}")
    print(f"Pass gate: {metrics['pass_gate']}")
    print(f"Total cases: {metrics['total_cases']}")
    print(f"Fallback count: {metrics['fallback_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
