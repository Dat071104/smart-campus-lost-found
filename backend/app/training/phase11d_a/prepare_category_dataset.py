from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    DEFAULT_DATASET_DIR,
    DEFAULT_KAGGLE_BUNDLE_DIR,
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPLIT_SEED,
    DEFAULT_TARGET_PER_CATEGORY,
    DEFAULT_TARGET_TOTAL,
)
from app.training.phase11d_a.dataset_prep import (
    build_validated_record,
    create_dry_run_scaffold,
    is_near_duplicate,
    normalize_example_text,
    parse_category_teacher_response,
    write_live_outputs,
)
from app.training.phase11d_a.teacher_client import DeepSeekCategoryTeacherClient


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Prepare Phase 11D-A synthetic category dataset artifacts without running training."
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--kaggle-bundle-dir", type=Path, default=DEFAULT_KAGGLE_BUNDLE_DIR)
    parser.add_argument("--split-seed", type=int, default=DEFAULT_SPLIT_SEED)
    parser.add_argument("--target-per-category", type=int, default=DEFAULT_TARGET_PER_CATEGORY)
    parser.add_argument("--dry-run", action="store_true", help="Write scaffold artifacts only and never call DeepSeek.")
    parser.add_argument("--live-teacher", action="store_true", help="Call DeepSeek to generate synthetic examples.")
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--max-batches-per-bucket", type=int, default=12)
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    output_root = args.output_root
    dataset_dir = args.dataset_dir
    kaggle_bundle_dir = args.kaggle_bundle_dir

    if args.target_per_category != DEFAULT_TARGET_PER_CATEGORY:
        raise SystemExit(
            f"Phase 11D-A target_per_category is fixed at {DEFAULT_TARGET_PER_CATEGORY}. "
            "Do not change the category quota in repo automation."
        )

    if args.live_teacher and args.dry_run:
        raise SystemExit("Choose either --dry-run or --live-teacher, not both.")

    if not args.live_teacher:
        manifest = create_dry_run_scaffold(
            output_root=output_root,
            dataset_dir=dataset_dir,
            kaggle_bundle_dir=kaggle_bundle_dir,
            split_seed=args.split_seed,
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    client = DeepSeekCategoryTeacherClient()
    client.ensure_ready_or_exit()

    teacher_calls = 0
    ordinal = 1
    existing_normalized: set[str] = set()
    records = []
    for category in ALLOWED_CATEGORIES:
        for locale, post_type, target_count in _bucket_plan_for_category():
            collected = 0
            batch_index = 1
            while collected < target_count and batch_index <= args.max_batches_per_bucket:
                request_count = min(args.batch_size, target_count - collected)
                raw_content = client.generate_examples(
                    category=category,
                    locale=locale,
                    post_type=post_type,
                    count=request_count,
                    batch_index=batch_index,
                )
                teacher_calls += 1
                examples = parse_category_teacher_response(
                    raw_content=raw_content,
                    expected_category=category,
                    expected_locale=locale,
                    expected_post_type=post_type,
                )
                for example in examples:
                    if is_near_duplicate(example.input_text, existing_normalized):
                        continue
                    records.append(build_validated_record(ordinal=ordinal, example=example))
                    existing_normalized.add(normalize_example_text(example.input_text))
                    ordinal += 1
                    collected += 1
                    if collected >= target_count:
                        break
                batch_index += 1

            if collected < target_count:
                raise SystemExit(
                    f"Unable to reach target count for category={category} locale={locale} post_type={post_type}. "
                    f"Collected {collected}/{target_count} after {args.max_batches_per_bucket} batches."
                )

    if len(records) != DEFAULT_TARGET_TOTAL:
        raise SystemExit(f"Validated record count mismatch: got {len(records)}, expected {DEFAULT_TARGET_TOTAL}")

    manifest = write_live_outputs(
        records=records,
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=args.split_seed,
        teacher_calls=teacher_calls,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def _bucket_plan_for_category() -> list[tuple[str, str, int]]:
    return [
        ("vi", "lost", 25),
        ("vi", "found", 25),
        ("en", "lost", 10),
        ("en", "found", 10),
    ]


if __name__ == "__main__":
    raise SystemExit(main())
