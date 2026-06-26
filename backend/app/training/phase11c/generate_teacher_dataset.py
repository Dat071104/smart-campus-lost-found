from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.models.enums import PostCategory, enum_values
from app.services.sanitizer import contains_raw_pii, sanitize_text
from app.training.phase11c.schemas import PATCH_PRESETS, SUPPORTED_DATASET_SIZES, TrainingSample
from app.training.phase11c.teacher_client import DeepSeekTeacherClient


SYNTHETIC_SEEDS = {
    "rewrite_public_post": [
        ("vi", "student_card", "Mất thẻ sinh viên ở thư viện, gặp tại bàn thông tin để nhận lại."),
        ("vi", "wallet", "Nhặt được ví màu đen gần nhà xe, vui lòng mô tả đặc điểm để nhận."),
        ("en", "phone", "Found a phone near lecture hall B2. Please describe the lock-screen case to claim it."),
        ("en", "electronics", "Lost wireless earbuds in the study area. Share a matching detail through the app."),
    ],
    "suggest_category": [
        ("vi", "student_card", "Nhặt được thẻ sinh viên trước cổng trường."),
        ("vi", "vehicle_related", "Mất thẻ giữ xe ở bãi A5."),
        ("en", "wallet", "Lost a brown wallet in the cafeteria."),
        ("en", "key", "Found a ring of keys with a rabbit keychain."),
    ],
    "detect_soft_pii": [
        ("vi", "other", "Hẹn giao nhận tại phòng học B1-204 sau giờ giải lao."),
        ("vi", "other", "Bạn có thể nhắn qua nhóm lớp để xác minh thêm."),
        ("en", "other", "Meet me after the 10:15 class beside the west gate."),
        ("en", "other", "The owner mentioned a private study group contact."),
    ],
}


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Phase 11C synthetic teacher dataset scaffold.")
    parser.add_argument("--patch", choices=tuple(PATCH_PRESETS), required=True)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--call-teacher", action="store_true")
    return parser


def generate_patch_preview(patch_id: str, count: int) -> dict:
    preset = PATCH_PRESETS[patch_id]
    if count not in SUPPORTED_DATASET_SIZES and not (preset.min_examples <= count <= preset.max_examples):
        raise SystemExit(
            f"Count {count} is outside the prepared range for patch {patch_id}. "
            f"Use one of {SUPPORTED_DATASET_SIZES} or stay within {preset.min_examples}-{preset.max_examples}."
        )
    if preset.gated_until:
        raise SystemExit(f"Patch {patch_id} is gated: {preset.gated_until}")

    seeds = SYNTHETIC_SEEDS[preset.task]
    return {
        "patch": patch_id,
        "task": preset.task,
        "requested_examples": count,
        "seed_count": len(seeds),
        "recommended_range": [preset.min_examples, preset.max_examples],
        "note": "Synthetic only. Teacher API calls are disabled unless --call-teacher is passed.",
    }


def build_training_sample(record_id: str, task: str, locale: str, category: str, input_text: str, target_json: dict) -> TrainingSample:
    return TrainingSample.model_validate(
        {
            "id": record_id,
            "task": task,
            "input_text": input_text,
            "sanitized_input": sanitize_text(input_text),
            "target_json": target_json,
            "safety_labels": {
                "contains_raw_pii": contains_raw_pii(input_text),
                "contains_soft_pii": bool(target_json.get("contains_soft_pii", False)),
            },
            "category": category,
            "locale": locale,
            "source": "synthetic",
            "teacher_model": "deepseek-v4-pro",
            "validation_status": "passed",
        }
    )


def main() -> int:
    args = build_arg_parser().parse_args()
    preview = generate_patch_preview(args.patch, args.count)
    print(json.dumps(preview, ensure_ascii=False, indent=2))

    if not args.call_teacher:
        return 0

    preset = PATCH_PRESETS[args.patch]
    client = DeepSeekTeacherClient()
    client.ensure_ready_or_exit()
    if not args.output:
        raise SystemExit("--output is required when --call-teacher is enabled.")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    seeds = SYNTHETIC_SEEDS[preset.task]
    written = 0
    with args.output.open("w", encoding="utf-8") as handle:
        while written < args.count:
            locale, category, input_text = seeds[written % len(seeds)]
            target_json = client.generate(task=preset.task, input_text=input_text, locale=locale, category=category)
            sample = build_training_sample(
                record_id=f"train_{written + 1:06d}",
                task=preset.task,
                locale=locale,
                category=category if category in enum_values(PostCategory) else "other",
                input_text=input_text,
                target_json=target_json,
            )
            handle.write(json.dumps(sample.model_dump(), ensure_ascii=False) + "\n")
            written += 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
