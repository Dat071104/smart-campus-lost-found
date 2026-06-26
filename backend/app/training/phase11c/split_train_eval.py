from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from app.services.sanitizer import sanitize_text


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic train/validation/held-out eval split for Phase 11C.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--train-ratio", type=float, default=0.8)
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--eval-ratio", type=float, default=0.1)
    parser.add_argument("--overwrite", action="store_true", help="Allow overwriting existing split output files.")
    return parser


def load_jsonl(path: Path) -> list[dict]:
    records: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def make_group_key(record: dict) -> str:
    text = record.get("sanitized_input") or sanitize_text(record.get("input_text", "")) or ""
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    normalized = re.sub(r"[^a-z0-9àáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳýỷỹ ]", "", normalized)
    fingerprint = hashlib.sha256(f"{record.get('task','')}|{record.get('category','')}|{normalized}".encode("utf-8")).hexdigest()
    return fingerprint


def split_records(
    records: list[dict],
    seed: int = 11,
    train_ratio: float = 0.8,
    validation_ratio: float = 0.1,
    eval_ratio: float = 0.1,
) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        grouped[make_group_key(record)].append(record)

    group_keys = sorted(grouped)
    random.Random(seed).shuffle(group_keys)

    total_groups = len(group_keys)
    train_cutoff = int(total_groups * train_ratio)
    validation_cutoff = train_cutoff + int(total_groups * validation_ratio)

    partitions = {"train": [], "validation": [], "held_out_eval": []}
    for index, key in enumerate(group_keys):
        if index < train_cutoff:
            bucket = "train"
        elif index < validation_cutoff:
            bucket = "validation"
        else:
            bucket = "held_out_eval"
        partitions[bucket].extend(grouped[key])

    return partitions


def write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> int:
    args = build_arg_parser().parse_args()
    ratio_sum = round(args.train_ratio + args.validation_ratio + args.eval_ratio, 6)
    if ratio_sum != 1.0:
        raise SystemExit("train/validation/eval ratios must sum to 1.0")

    records = load_jsonl(args.input)
    partitions = split_records(
        records,
        seed=args.seed,
        train_ratio=args.train_ratio,
        validation_ratio=args.validation_ratio,
        eval_ratio=args.eval_ratio,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)

    target_files = ["train.jsonl", "validation.jsonl", "held_out_eval.jsonl"]
    existing = [args.output_dir / name for name in target_files if (args.output_dir / name).exists()]
    if existing and not args.overwrite:
        names = ", ".join(str(f.name) for f in existing)
        raise SystemExit(
            f"Split output already exists. Use --overwrite or choose a new output directory. "
            f"Existing files: {names}"
        )

    for bucket, bucket_records in partitions.items():
        write_jsonl(args.output_dir / f"{bucket}.jsonl", bucket_records)

    summary = {key: len(value) for key, value in partitions.items()}
    print(json.dumps({"seed": args.seed, "counts": summary}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
