"""
Phase 11C backup template for TRL SFTTrainer + QLoRA.

This file is intentionally non-executing by default.
Set RUN_TRAINING=1 in the external environment after you fill in the placeholders.
"""
from __future__ import annotations

import os
from pathlib import Path


def build_template() -> str:
    return """
from datasets import load_dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import SFTConfig, SFTTrainer

DATASET_PATH = "REPLACE_WITH_JSONL_PATH"
OUTPUT_DIR = "REPLACE_WITH_OUTPUT_DIR_OUTSIDE_REPO"
MODEL_NAME = "Qwen/Qwen2.5-7B-Instruct"

bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_use_double_quant=True,
    bnb_4bit_compute_dtype="bfloat16",
)

lora_config = LoraConfig(
    r=16,
    lora_alpha=32,
    lora_dropout=0.05,
    bias="none",
    task_type="CAUSAL_LM",
)

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, trust_remote_code=True)
model = AutoModelForCausalLM.from_pretrained(
    MODEL_NAME,
    quantization_config=bnb_config,
    device_map="auto",
    trust_remote_code=True,
)

dataset = load_dataset("json", data_files=DATASET_PATH, split="train")

trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=dataset,
    peft_config=lora_config,
    args=SFTConfig(
        output_dir=OUTPUT_DIR,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        num_train_epochs=3,
        logging_steps=10,
        save_strategy="steps",
        save_steps=100,
        eval_strategy="no",
        max_seq_length=1024,
    ),
)

if __name__ == "__main__":
    raise SystemExit("Template only. Start training manually in Kaggle/Colab after review.")
"""


def main() -> int:
    target = os.getenv("PHASE11C_TRL_TEMPLATE_OUT")
    if not target:
        print(build_template())
        return 0

    path = Path(target)
    path.write_text(build_template().lstrip(), encoding="utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    if os.getenv("RUN_TRAINING") == "1":
        raise SystemExit("This reference template must not start training by default.")
    raise SystemExit(main())
