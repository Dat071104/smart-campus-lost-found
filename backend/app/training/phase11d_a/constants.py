from __future__ import annotations

from pathlib import Path


ALLOWED_TASK = "suggest_category"
ALLOWED_CATEGORIES = (
    "student_card",
    "wallet",
    "phone",
    "key",
    "electronics",
    "vehicle_related",
    "other",
)
ALLOWED_LOCALES = ("vi", "en")
ALLOWED_POST_TYPES = ("lost", "found")
DEFAULT_SPLIT_SEED = 11
DEFAULT_TARGET_PER_CATEGORY = 70
DEFAULT_VI_COUNT_PER_CATEGORY = 50
DEFAULT_TARGET_TOTAL = len(ALLOWED_CATEGORIES) * DEFAULT_TARGET_PER_CATEGORY
DEFAULT_TEACHER_MODEL = "deepseek-v4-pro"
ALLOWED_TEACHER_MODELS = ("deepseek-v4-pro", "deepseek-v4-flash")
PROMPT_VERSION = "phase11d_a_category_teacher_v1"
# Safer prompt variant for difficult buckets: neutral item-only descriptions,
# avoids first-person pronouns and contact/ownership phrases.
SAFE_PROMPT_VARIANT = (
    "IMPORTANT: Write neutral item-only descriptions only. "
    "Do NOT use: tôi, mình, my, I, me, liên hệ, nhận lại, của bạn, của tôi, owner name, "
    "contact, call, claim, please contact, or any ownership/contact phrase. "
    "Example safe style: 'Một ví màu đen được tìm thấy gần căn tin.' "
    "Every input_text must describe only the item and location."
)

DEFAULT_OUTPUT_ROOT = Path(r"D:\LNF_external_runs\phase11d_a")
DEFAULT_DATASET_DIR = DEFAULT_OUTPUT_ROOT / "dataset"
DEFAULT_KAGGLE_BUNDLE_DIR = DEFAULT_OUTPUT_ROOT / "kaggle_bundle"

DATASET_FILENAME = "category_synth_validated_490.json"
TRAIN_FILENAME = "train.json"
VAL_FILENAME = "val.json"
HELDOUT_FILENAME = "heldout.json"
MANIFEST_FILENAME = "dataset_manifest.json"
PII_SCAN_FILENAME = "pii_scan_report.json"
SPLIT_REPORT_FILENAME = "split_report.md"
DATASET_INFO_FILENAME = "dataset_info.json"
KAGGLE_METADATA_TEMPLATE_FILENAME = "kaggle_dataset_metadata_template.json"

LLAMAFACTORY_DATASET_NAME = "phase11d_a_category_train"
LLAMAFACTORY_VAL_NAME = "phase11d_a_category_val"
LLAMAFACTORY_HELDOUT_NAME = "phase11d_a_category_heldout"

SYSTEM_PROMPT = (
    "You generate synthetic campus lost-and-found category training examples only. "
    "Use fictional details, never real people or institutions, and never include PII. "
    "Return strict JSON only with no markdown or explanation. "
    "CRITICAL: input_text must NEVER contain personal names, student IDs, phone numbers, "
    "email addresses, citizen IDs, license plates, room numbers, or any identifying information. "
    "Every input_text will be rejected if it contains uncensored personal identifiers."
)

PROMPT_RULES = (
    "Task: suggest_category only.",
    "Allowed categories: student_card, wallet, phone, key, electronics, vehicle_related, other.",
    "Allowed locales: vi, en.",
    "Allowed post_type values: lost, found.",
    "Campus context only: classrooms, libraries, cafeterias, hallways, dorm study areas, parking lots, bus stops, school gates.",
    "ABSOLUTELY FORBIDDEN in input_text: personal names (e.g. Nguyen Van A, John Smith), student IDs (e.g. 2251120345), phone numbers (e.g. 0938123432), email addresses, citizen ID numbers, license plates, room numbers, delivery instructions, social handles, or any text that could identify a real person.",
    "VIOLATION of the no-PII rule causes immediate rejection. Use generic descriptions like 'near the library', 'by the cafeteria', 'in the hallway', 'at the parking lot' instead.",
    "No extra keys, no prose, no apology, no notes outside JSON.",
    "Every input_text must be at least 12 characters, natural sounding, and distinct from the others in the batch.",
)

# ---------------------------------------------------------------------------
# Smoke-mode constants — used ONLY by --smoke-live-teacher path.
# These values must NEVER be referenced by the official generation path.
# ---------------------------------------------------------------------------
SMOKE_DEFAULT_PER_CATEGORY = 5
SMOKE_OUTPUT_DIR_NAME = "smoke_dataset"
SMOKE_DATASET_FILENAME = "category_synth_smoke.json"
SMOKE_MANIFEST_FILENAME = "smoke_manifest.json"
SMOKE_SPLIT_REPORT_FILENAME = "smoke_split_report.md"
