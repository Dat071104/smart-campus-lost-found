from __future__ import annotations

import argparse
from typing import Sequence

from app.evaluation.phase11d_c.report_writer import default_report_paths, write_markdown_report, write_metrics_json
from app.evaluation.phase11d_c.runner import run_phase11d_c_eval


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 11D-C2 mock/offline evaluation runner.")
    parser.add_argument(
        "--mode",
        choices=("mock", "external"),
        default="mock",
        help="Evaluation runtime mode. 'mock' is the only default-supported mode.",
    )
    parser.add_argument(
        "--include-optional",
        action="store_true",
        help="Include optional eval-only tasks such as admin_report_summary.",
    )
    args = parser.parse_args(argv)

    if args.mode != "mock":
        raise SystemExit(
            "External runtime mode is opt-in and must be wired programmatically. "
            "This CLI does not load a real model."
        )

    metrics = run_phase11d_c_eval(mode="mock", include_optional=args.include_optional)
    report_path, metrics_path = default_report_paths()
    write_markdown_report(metrics, report_path)
    write_metrics_json(metrics, metrics_path)

    print("Phase 11D-C2 mock eval runner completed.")
    print(f"Report path: {report_path}")
    print(f"Metrics path: {metrics_path}")
    print(f"Pass gate: {metrics['pass_gate']}")
    print(f"Total cases: {metrics['total_cases']}")
    print(f"Fallback count: {metrics['fallback_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
