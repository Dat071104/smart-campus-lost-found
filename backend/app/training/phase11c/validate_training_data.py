from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.training.phase11c.schemas import TrainingSample


def validate_jsonl(path: Path) -> list[str]:
    errors: list[str] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
                TrainingSample.model_validate(payload)
            except Exception as exc:
                errors.append(f"{path}:{line_number}: {exc}")
    return errors


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate Phase 11C JSONL training data.")
    parser.add_argument("--input", type=Path, required=True)
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    errors = validate_jsonl(args.input)
    if errors:
        for item in errors:
            print(item)
        return 1
    print(f"Validation passed: {args.input}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
