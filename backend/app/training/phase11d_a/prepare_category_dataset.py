from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    ALLOWED_TEACHER_MODELS,
    DATASET_FILENAME,
    DEFAULT_DATASET_DIR,
    DEFAULT_KAGGLE_BUNDLE_DIR,
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPLIT_SEED,
    DEFAULT_TARGET_PER_CATEGORY,
    DEFAULT_TARGET_TOTAL,
    DEFAULT_TEACHER_MODEL,
    MANIFEST_FILENAME,
    PII_SCAN_FILENAME,
    SMOKE_DEFAULT_PER_CATEGORY,
)
from app.training.phase11d_a.dataset_prep import (
    TopUpNotAllowedError,
    _write_json,
    build_curated_top_up_records,
    build_dataset_manifest,
    build_pii_scan_report,
    build_validated_record,
    compute_missing_buckets,
    create_dry_run_scaffold,
    is_near_duplicate,
    load_curated_top_up_examples,
    load_partial_live_dataset,
    normalize_example_text,
    normalize_teacher_validation_error,
    parse_category_teacher_response,
    write_live_outputs,
    write_smoke_outputs,
)
from app.training.phase11d_a.teacher_client import (
    DeepSeekCategoryTeacherClient,
    DeepSeekTeacherConfig,
    TeacherConfigError,
    TeacherValidationError,
)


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
    # Configurable teacher model (no API key allowed here).
    # ------------------------------------------------------------------
    parser.add_argument(
        "--teacher-model",
        type=str,
        default=None,
        metavar="MODEL",
        help=(
            f"Override DeepSeek teacher model. Allowed: {', '.join(ALLOWED_TEACHER_MODELS)}. "
            f"Env fallback: DEEPSEEK_TEACHER_MODEL. Default: {DEFAULT_TEACHER_MODEL}."
        ),
    )
    # ------------------------------------------------------------------
    # Top-up / resume flags.
    # ------------------------------------------------------------------
    parser.add_argument(
        "--resume-live-failure",
        "--top-up-live",
        dest="resume_live_failure",
        action="store_true",
        help=(
            "Resume a previous --live-teacher run that wrote a live_failure manifest. "
            "Reads existing partial dataset, computes missing bucket records, and "
            "generates only what is needed to reach 490 accepted records. "
            "Refuses if split_frozen=true or no live_failure manifest exists."
        ),
    )
    parser.add_argument(
        "--curated-top-up-file",
        type=Path,
        metavar="PATH",
        help=(
            "Read curated synthetic examples from PATH and complete a live_failure dataset "
            "without any DeepSeek/API call. Allowed only when the current manifest has "
            "mode=live_failure and split_frozen=false."
        ),
    )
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
    # Teacher model validation — resolve before any API call.
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Mutual-exclusion guards.
    # ------------------------------------------------------------------
    active_modes = sum([
        bool(args.live_teacher),
        bool(args.dry_run),
        bool(args.smoke_live_teacher),
        bool(args.resume_live_failure),
        bool(args.curated_top_up_file),
    ])
    if active_modes > 1:
        raise SystemExit(
            "Choose exactly one mode: --dry-run, --live-teacher, --smoke-live-teacher, "
            "--resume-live-failure / --top-up-live, or --curated-top-up-file."
        )

    if args.smoke_per_category != SMOKE_DEFAULT_PER_CATEGORY and not args.smoke_live_teacher:
        raise SystemExit("--smoke-per-category is only valid when --smoke-live-teacher is also passed.")

    # ------------------------------------------------------------------
    # Dry-run (default safe path).
    # ------------------------------------------------------------------
    if (
        not args.live_teacher
        and not args.smoke_live_teacher
        and not args.resume_live_failure
        and not args.curated_top_up_file
    ):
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
        teacher_config = _load_teacher_config(args.teacher_model)
        return _run_smoke(args, output_root, teacher_config)

    # ------------------------------------------------------------------
    # Top-up / resume path.
    # ------------------------------------------------------------------
    if args.resume_live_failure:
        teacher_config = _load_teacher_config(args.teacher_model)
        return _run_topup(args, output_root, dataset_dir, kaggle_bundle_dir, teacher_config)

    # ------------------------------------------------------------------
    # Curated manual top-up path.
    # ------------------------------------------------------------------
    if args.curated_top_up_file:
        return _run_curated_topup(args, output_root, dataset_dir, kaggle_bundle_dir)

    # ------------------------------------------------------------------
    # Official live-teacher path.
    # ------------------------------------------------------------------
    teacher_config = _load_teacher_config(args.teacher_model)
    return _run_live(args, output_root, dataset_dir, kaggle_bundle_dir, teacher_config)


def _load_teacher_config(model_override: str | None) -> DeepSeekTeacherConfig:
    try:
        return DeepSeekTeacherConfig.from_env(model_override=model_override)
    except TeacherConfigError as exc:
        raise SystemExit(str(exc)) from exc


def _run_smoke(args: argparse.Namespace, output_root: Path, teacher_config: DeepSeekTeacherConfig) -> int:
    smoke_per_category: int = args.smoke_per_category

    # Ensure stdout can handle Unicode on Windows.
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass

    client = DeepSeekCategoryTeacherClient(config=teacher_config)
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
    teacher_config: DeepSeekTeacherConfig,
) -> int:
    client = DeepSeekCategoryTeacherClient(config=teacher_config)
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
            teacher_model=teacher_config.model,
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
        teacher_model=teacher_config.model,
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
    teacher_model: str = "deepseek-v4-pro",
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
        teacher_model=teacher_model,
    )
    manifest["rejected_batch_count"] = rejected_batch_count
    manifest["rejection_reasons"] = rejection_reasons or {}

    _write_json(dataset_dir / DATASET_FILENAME, dataset_payload)
    _write_json(dataset_dir / MANIFEST_FILENAME, manifest)
    _write_json(dataset_dir / PII_SCAN_FILENAME, pii_report)

    print(json.dumps(manifest, ensure_ascii=False, indent=2))


def _run_curated_topup(
    args: argparse.Namespace,
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
) -> int:
    """Complete a partial live_failure dataset using curated synthetic examples only."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    try:
        existing_records, old_manifest = load_partial_live_dataset(dataset_dir)
    except TopUpNotAllowedError as exc:
        raise SystemExit(f"[CURATED-TOP-UP] Refused: {exc}") from exc

    missing_buckets = compute_missing_buckets(existing_records)
    total_needed = sum(gap for _, _, _, gap in missing_buckets)
    print(
        f"[CURATED-TOP-UP] Existing records: {len(existing_records)}. "
        f"Still needed: {total_needed} across {len(missing_buckets)} bucket(s)."
    )
    if not missing_buckets:
        print("[CURATED-TOP-UP] All buckets already at target. No curated merge needed.")
        return 0

    try:
        curated_examples = load_curated_top_up_examples(args.curated_top_up_file)
        curated_records = build_curated_top_up_records(
            existing_records=existing_records,
            curated_examples=curated_examples,
        )
    except ValueError as exc:
        raise SystemExit(f"[CURATED-TOP-UP] Rejected: {exc}") from exc

    all_records = existing_records + curated_records
    if len(all_records) != DEFAULT_TARGET_TOTAL:
        raise SystemExit(
            f"[CURATED-TOP-UP] Rejected: expected exactly {DEFAULT_TARGET_TOTAL} accepted records after merge, "
            f"got {len(all_records)}."
        )

    manifest = write_live_outputs(
        records=all_records,
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=args.split_seed,
        teacher_calls=old_manifest.get("teacher_calls", 0),
        validation_passed=True,
        rejected_batch_count=old_manifest.get("rejected_batch_count", 0),
        rejection_reasons=dict(old_manifest.get("rejection_reasons", {})),
        teacher_model=old_manifest.get("teacher_model", DEFAULT_TEACHER_MODEL),
        manifest_extras={
            "curated_top_up": True,
            "curated_top_up_file": str(args.curated_top_up_file),
            "curated_records_added": len(curated_records),
            "curated_teacher_calls": 0,
        },
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(
        f"[CURATED-TOP-UP] SUCCESS: merged {len(curated_records)} curated records to reach "
        f"{DEFAULT_TARGET_TOTAL}/{DEFAULT_TARGET_TOTAL}. split_frozen=true written."
    )
    return 0


def _run_topup(
    args: argparse.Namespace,
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
    teacher_config: DeepSeekTeacherConfig,
) -> int:
    """Top-up / resume a partial live_failure run.

    Reads the existing partial dataset, computes missing buckets versus the
    official target distribution, generates only the missing records, then
    either writes a successful live manifest (validation_passed=True,
    split_frozen=True, exactly 490 records) or an updated live_failure
    manifest with the new accepted count and rejection summary.

    Guards:
    * Refuses if no live_failure manifest exists.
    * Refuses if split_frozen=True.
    * target_per_category=70 is never reduced.
    * All existing validation (parser, PII, near-duplicate, schema) is reused.
    """
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass

    # --- Precondition checks ---
    try:
        existing_records, old_manifest = load_partial_live_dataset(dataset_dir)
    except TopUpNotAllowedError as exc:
        raise SystemExit(f"[TOP-UP] Refused: {exc}") from exc

    missing_buckets = compute_missing_buckets(existing_records)
    total_needed = sum(gap for _, _, _, gap in missing_buckets)
    print(
        f"[TOP-UP] Existing records: {len(existing_records)}. "
        f"Still needed: {total_needed} across {len(missing_buckets)} bucket(s)."
    )
    if not missing_buckets:
        print("[TOP-UP] All buckets already at target. No generation needed.")
        return 0

    client = DeepSeekCategoryTeacherClient(config=teacher_config)
    client.ensure_ready_or_exit()

    # Seed existing normalized texts for duplicate detection.
    existing_normalized: set[str] = {
        normalize_example_text(r.input_text) for r in existing_records
    }

    # Next ordinal continues from existing dataset length.
    ordinal = len(existing_records) + 1
    new_records: list = []
    teacher_calls = 0
    rejected_batch_count = 0
    rejection_reasons: Counter[str] = Counter()

    # "Difficult" bucket keys that benefit from the safe prompt variant.
    _DIFFICULT_BUCKETS: set[str] = {
        "wallet|vi|lost",
        "phone|vi|found",
        "key|vi|found",
        "vehicle_related|vi|lost",
        "vehicle_related|vi|found",
    }

    for category, locale, post_type, gap in missing_buckets:
        bucket_key = f"{category}|{locale}|{post_type}"
        use_safe_variant = bucket_key in _DIFFICULT_BUCKETS
        collected = 0
        batch_index = 1
        while collected < gap and batch_index <= args.max_batches_per_bucket:
            request_count = min(args.batch_size, gap - collected)
            try:
                raw_content = client.generate_examples(
                    category=category,
                    locale=locale,
                    post_type=post_type,
                    count=request_count,
                    batch_index=batch_index,
                    safe_variant=use_safe_variant,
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
                new_records.append(
                    build_validated_record(
                        ordinal=ordinal,
                        example=example,
                        teacher_model=teacher_config.model,
                    )
                )
                existing_normalized.add(normalize_example_text(example.input_text))
                ordinal += 1
                collected += 1
                if collected >= gap:
                    break
            batch_index += 1

        if collected < gap:
            print(
                f"[TOP-UP] Bucket shortfall: category={category} locale={locale} "
                f"post_type={post_type}: collected {collected}/{gap} "
                f"after {args.max_batches_per_bucket} batches."
            )

    if rejection_reasons:
        print(
            "[TOP-UP] Teacher batch rejections summary:\n"
            + "\n".join(
                f"  - [{count}x] {reason}"
                for reason, count in rejection_reasons.most_common()
            )
            + f"\n  Total rejected batches: {rejected_batch_count}"
        )

    all_records = existing_records + new_records
    cumulative_teacher_calls = old_manifest.get("teacher_calls", 0) + teacher_calls
    cumulative_rejected = old_manifest.get("rejected_batch_count", 0) + rejected_batch_count
    cumulative_reasons: dict[str, int] = dict(old_manifest.get("rejection_reasons", {}))
    for code, count in rejection_reasons.items():
        cumulative_reasons[code] = cumulative_reasons.get(code, 0) + count

    if len(all_records) == DEFAULT_TARGET_TOTAL:
        manifest = write_live_outputs(
            records=all_records,
            output_root=output_root,
            dataset_dir=dataset_dir,
            kaggle_bundle_dir=kaggle_bundle_dir,
            split_seed=args.split_seed,
            teacher_calls=cumulative_teacher_calls,
            validation_passed=True,
            rejected_batch_count=cumulative_rejected,
            rejection_reasons=cumulative_reasons,
            teacher_model=teacher_config.model,
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        print(
            f"[TOP-UP] SUCCESS: {len(all_records)}/{DEFAULT_TARGET_TOTAL} records accepted. "
            "split_frozen=true written."
        )
        return 0

    # Still not at target. Write updated live_failure manifest.
    print(
        f"[TOP-UP] Target not met: {len(all_records)}/{DEFAULT_TARGET_TOTAL} after top-up. "
        f"Writing updated live_failure manifest to {dataset_dir}."
    )
    _write_failure_live_report(
        records=all_records,
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=args.split_seed,
        teacher_calls=cumulative_teacher_calls,
        rejected_batch_count=cumulative_rejected,
        rejection_reasons=cumulative_reasons,
        teacher_model=teacher_config.model,
    )
    return 1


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
