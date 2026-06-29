from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    DATASET_FILENAME,
    DEFAULT_DATASET_DIR,
    DEFAULT_KAGGLE_BUNDLE_DIR,
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPLIT_SEED,
    DEFAULT_TARGET_PER_CATEGORY,
    DEFAULT_TARGET_TOTAL,
    MANIFEST_FILENAME,
    PII_SCAN_FILENAME,
    SMOKE_DEFAULT_PER_CATEGORY,
)
from app.training.phase11d_a.dataset_prep import (
    _write_json,
    build_dataset_manifest,
    build_pii_scan_report,
    build_validated_record,
    create_dry_run_scaffold,
    is_near_duplicate,
    normalize_example_text,
    normalize_teacher_validation_error,
    parse_category_teacher_response,
    write_live_outputs,
    write_smoke_outputs,
)
from app.training.phase11d_a.teacher_client import DeepSeekCategoryTeacherClient, TeacherValidationError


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

    # Ensure stdout can handle Unicode on Windows.
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass

    client = DeepSeekCategoryTeacherClient()
    client.ensure_ready_or_exit()

    teacher_calls = 0
    ordinal = 1
    existing_normalized: set[str] = set()
    records = []
    rejected_batch_count = 0
    rejection_reasons: Counter[str] = Counter()
    smoke_target_met = True

    for category in ALLOWED_CATEGORIES:
        for locale, post_type, target_count in _smoke_bucket_plan_for_category(smoke_per_category):
            collected = 0
            batch_index = 1
            while collected < target_count and batch_index <= args.max_batches_per_bucket:
                request_count = min(args.batch_size, target_count - collected)
                try:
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
                except TeacherValidationError as exc:
                    teacher_calls += 1
                    rejected_batch_count += 1
                    code = normalize_teacher_validation_error(exc)
                    rejection_reasons[code] += 1
                    batch_index += 1
                    continue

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
                smoke_target_met = False

    if rejection_reasons:
        print(
            "[SMOKE] Teacher batch rejections summary:\n"
            + "\n".join(
                f"  - [{count}x] {reason}"
                for reason, count in rejection_reasons.most_common()
            )
            + f"\n  Total rejected batches: {rejected_batch_count}"
        )

    manifest = write_smoke_outputs(
        records=records,
        output_root=output_root,
        smoke_per_category=smoke_per_category,
        split_seed=args.split_seed,
        teacher_calls=teacher_calls,
        accepted_count=len(records),
        rejected_batch_count=rejected_batch_count,
        rejection_reasons=dict(rejection_reasons),
        smoke_target_met=smoke_target_met,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

    if not smoke_target_met:
        total_target = smoke_per_category * len(ALLOWED_CATEGORIES)
        print(
            f"[SMOKE] Target not met: collected {len(records)}/{total_target} records. "
            f"Exiting non-zero. Output written to {manifest.get('smoke_dir', str(output_root))}"
        )
        return 1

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
    rejected_batch_count = 0
    rejection_reasons: Counter[str] = Counter()

    for category in ALLOWED_CATEGORIES:
        for locale, post_type, target_count in _bucket_plan_for_category():
            collected = 0
            batch_index = 1
            while collected < target_count and batch_index <= args.max_batches_per_bucket:
                request_count = min(args.batch_size, target_count - collected)
                try:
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
                except TeacherValidationError as exc:
                    teacher_calls += 1
                    rejected_batch_count += 1
                    code = normalize_teacher_validation_error(exc)
                    rejection_reasons[code] += 1
                    batch_index += 1
                    continue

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
                print(
                    f"[LIVE] Bucket target not met: category={category} locale={locale} "
                    f"post_type={post_type}: collected {collected}/{target_count} "
                    f"after {args.max_batches_per_bucket} batches."
                )

    if rejection_reasons:
        print(
            "[LIVE] Teacher batch rejections summary:\n"
            + "\n".join(
                f"  - [{count}x] {reason}"
                for reason, count in rejection_reasons.most_common()
            )
            + f"\n  Total rejected batches: {rejected_batch_count}"
        )

    if len(records) == DEFAULT_TARGET_TOTAL:
        manifest = write_live_outputs(
            records=records,
            output_root=output_root,
            dataset_dir=dataset_dir,
            kaggle_bundle_dir=kaggle_bundle_dir,
            split_seed=args.split_seed,
            teacher_calls=teacher_calls,
            validation_passed=True,
            rejected_batch_count=rejected_batch_count,
            rejection_reasons=dict(rejection_reasons),
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    # Failure path: target not met. Write partial failure report.
    print(f"[LIVE] Target not met: collected {len(records)}/{DEFAULT_TARGET_TOTAL} records. "
          f"Writing failure report to {dataset_dir}")

    _write_failure_live_report(
        records=records,
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=args.split_seed,
        teacher_calls=teacher_calls,
        rejected_batch_count=rejected_batch_count,
        rejection_reasons=dict(rejection_reasons),
    )
    return 1


def _write_failure_live_report(
    *,
    records: list,
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
    split_seed: int,
    teacher_calls: int,
    rejected_batch_count: int = 0,
    rejection_reasons: dict[str, int] | None = None,
) -> None:
    """Write a partial failure manifest when --live-teacher cannot reach 490 records.

    Writes all validated records along with a manifest marked validation_passed=false
    and split_frozen=false so the run can be inspected and retried.
    """
    dataset_dir.mkdir(parents=True, exist_ok=True)
    kaggle_bundle_dir.mkdir(parents=True, exist_ok=True)

    dataset_payload = [record.model_dump() for record in records]
    pii_report = build_pii_scan_report(records, mode="live_failure")

    manifest = build_dataset_manifest(
        mode="live_failure",
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=split_seed,
        generated_records=len(records),
        teacher_calls=teacher_calls,
        split_frozen=False,
        validation_passed=False,
    )
    manifest["rejected_batch_count"] = rejected_batch_count
    manifest["rejection_reasons"] = rejection_reasons or {}

    _write_json(dataset_dir / DATASET_FILENAME, dataset_payload)
    _write_json(dataset_dir / MANIFEST_FILENAME, manifest)
    _write_json(dataset_dir / PII_SCAN_FILENAME, pii_report)

    print(json.dumps(manifest, ensure_ascii=False, indent=2))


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
