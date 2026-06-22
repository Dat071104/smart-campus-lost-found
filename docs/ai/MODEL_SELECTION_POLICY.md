# Model Selection Policy

## Policy objective

Chon model va runtime cho embedding/sanitizer theo nguyen tac MVP-first, privacy-first, fallback-first.

## Mandatory baseline

- App phai hoat dong voi `USE_LOCAL_AI=false`
- Rule-based masking la mandatory baseline
- AI khong duoc phep bypass post-check hoac public/private boundary

## Embedding policy

### Primary candidate

- `MiniLM`

### Secondary candidate

- `bge-m3`

### Decision rule

- Bat dau bang MiniLM vi nhe, de deploy, de benchmark.
- Chi chuyen sang `bge-m3` neu ket qua matching khong dat va chi phi van hanh van chap nhan duoc.

## Local LLM policy

### Primary candidate

- `Qwen3 8B`

### Fallback candidate

- `Qwen2.5 7B-Instruct`

### Runtime priority

1. Ollama
2. vLLM chi khi can throughput/serving cao hon

## Allowed AI responsibilities

- Rewrite public-safe post sau khi da pre-mask
- Detect soft PII de de xuat canh bao
- Suggest category

## Forbidden AI responsibilities

- Quyết dinh public/private schema
- Tu publish bai
- Tu create match bo qua hard filters
- Thay the rule-based masking
- Tro thanh dependency de app co the chay

## Promotion criteria

Chi duoc dua AI vao flow thuc te khi:

- Co sample evaluation 30-50 truong hop
- Timeout/fallback da xac minh
- Post-check regex khong bi bypass
- Loi AI khong lam publish flow fail

## Fine-tuning policy

- Khong fine-tune trong MVP
- Chi xem xet sau Full MVP
- Can benchmark chung minh prompt-only khong du
- Tooling du kien: LLaMA-Factory + LoRA/QLoRA
