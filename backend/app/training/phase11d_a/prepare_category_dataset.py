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
    SMOKE_DEFAULT_PER_CATEGORY,
)
from app.training.phase11d_a.dataset_prep import (
    build_validated_record,
    create_dry_run_scaffold,
    is_near_duplicate,
    normalize_example_text,
    parse_category_teacher_response,
    write_live_outputs,
    write_smoke_outputs,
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
    # ------------------------------------------------------------------
    # Smoke-mode flags — separate from official generation path.
    # ------------------------------------------------------------------
    parser.add_argument(
        "--smoke-live-teacher",
        action="store_true",
        help=(
            "Run a small smoke test against the live DeepSeek teacher. "
            "Writes to smoke_dataset/ only. Never overwrites official dataset/. "
            "Output is NOT usable for training."
        ),
    )
    parser.add_argument(
        "--smoke-per-category",
        type=int,
        default=SMOKE_DEFAULT_PER_CATEGORY,
        help=(
            f"Records per category for smoke run (default: {SMOKE_DEFAULT_PER_CATEGORY}). "
            "Only used when --smoke-live-teacher is passed."
        ),
    )
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    output_root = args.output_root
    dataset_dir = args.dataset_dir
    kaggle_bundle_dir = args.kaggle_bundle_dir

    # ------------------------------------------------------------------
    # Official quota guard — NEVER relaxed.
    # ------------------------------------------------------------------
    if args.target_per_category != DEFAULT_TARGET_PER_CATEGORY:
        raise SystemExit(
            f"Phase 11D-A target_per_category is fixed at {DEFAULT_TARGET_PER_CATEGORY}. "
            "Do not change the category quota in repo automation."
        )

    # ------------------------------------------------------------------
    # Mutual-exclusion guards.
    # ------------------------------------------------------------------
    active_modes = sum([bool(args.live_teacher), bool(args.dry_run), bool(args.smoke_live_teacher)])
    if active_modes > 1:
        raise SystemExit(
            "Choose exactly one mode: --dry-run, --live-teacher, or --smoke-live-teacher."
        )

    if args.smoke_per_category != SMOKE_DEFAULT_PER_CATEGORY and not args.smoke_live_teacher:
        raise SystemExit("--smoke-per-category is only valid when --smoke-live-teacher is also passed.")

    # ------------------------------------------------------------------
    # Dry-run (default safe path).
    # ------------------------------------------------------------------
    if not args.live_teacher and not args.smoke_live_teacher:
        manifest = create_dry_run_scaffold(
            output_root=output_root,
            dataset_dir=dataset_dir,
            kaggle_bundle_dir=kaggle_bundle_dir,
            split_seed=args.split_seed,
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    # ------------------------------------------------------------------
    # Smoke live-teacher path.
    # ------------------------------------------------------------------
    if args.smoke_live_teacher:
        return _run_smoke(args, output_root)

    # ------------------------------------------------------------------
    # Official live-teacher path.
    # ------------------------------------------------------------------
    return _run_live(args, output_root, dataset_dir, kaggle_bundle_dir)


def _run_smoke(args: argparse.Namespace, output_root: Path) -> int:
    smoke_per_category: int = args.smoke_per_category

    client = DeepSeekCategoryTeacherClient()
    client.ensure_ready_or_exit()

    teacher_calls = 0
    ordinal = 1
    existing_normalized: set[str] = set()
    records = []

    for category in ALLOWED_CATEGORIES:
        for locale, post_type, target_count in _smoke_bucket_plan_for_category(smoke_per_category):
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
                    f"[SMOKE] Unable to reach target count for category={category} locale={locale} "
                    f"post_type={post_type}. Collected {collected}/{target_count} after "
                    f"{args.max_batches_per_bucket} batches."
                )

    manifest = write_smoke_outputs(
        records=records,
        output_root=output_root,
        smoke_per_category=smoke_per_category,
        split_seed=args.split_seed,
        teacher_calls=teacher_calls,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def _run_live(
    args: argparse.Namespace,
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
) -> int:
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


def _smoke_bucket_plan_for_category(smoke_per_category: int) -> list[tuple[str, str, int]]:
    """Distribute smoke_per_category records across 4 locale/post_type buckets.

    Proportional to the official bucket plan (vi:en = 5:2, lost:found = 1:1).
    For the default of 5 records per category the distribution is:
      vi/lost=2, vi/found=2, en/lost=1, en/found=0  (total=5, best-effort)
    Uses the same locale/post_type proportions as the official plan.
    Any remainder goes to vi/lost.
    """
    base = smoke_per_category
    vi_total = max(1, round(base * 5 / 7))
    en_total = base - vi_total
    vi_lost = max(0, (vi_total + 1) // 2)
    vi_found = vi_total - vi_lost
    en_lost = max(0, (en_total + 1) // 2)
    en_found = en_total - en_lost

    buckets = [
        ("vi", "lost", vi_lost),
        ("vi", "found", vi_found),
        ("en", "lost", en_lost),
        ("en", "found", en_found),
    ]
    # Filter out zero-count buckets to avoid wasted API calls.
    return [(locale, pt, count) for locale, pt, count in buckets if count > 0]


if __name__ == "__main__":
    raise SystemExit(main())
