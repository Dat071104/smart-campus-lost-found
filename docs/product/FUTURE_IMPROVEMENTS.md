# Future Improvements

This document catalogs features that are out of scope for the current MVP phase
but are planned for post-MVP iterations. Each entry includes rationale,
expected phase, and any blocking dependencies.

---

## Phase 12 — Admin & Expiry Hardening

- Report queue with admin moderation (hide/restore, audit log)
- Auto-expiry (30 days, extendable up to 3 times)
- Admin notification review

Status: Planned after Phase 11C or in parallel.

---

## Phase 12B / Phase 13 — Image PII Warning, OCR Assist & Redaction

**Problem**: Users may upload images of student cards, CCCD, IDs, wallets,
license plates, or documents. Sensitive information exists in image pixels
even if JSON text fields are sanitized.

**Proposed solution**: Privacy warning on upload, optional OCR-based auto-fill,
and redacted derivative generation for public display.

See:
- `docs/privacy/IMAGE_PRIVACY_POLICY.md`
- `docs/ai/IMAGE_PII_OCR_REDACTION_PLAN.md`

**Status**: Spec ready. Implementation blocks on:
1. Phase 12 admin/expiry stable
2. OCR library dependency review (Tesseract / PaddleOCR)
3. UX design for redaction preview/confirmation
4. Performance benchmark (OCR latency on campus hardware)

**Do not pull forward** unless mentor explicitly requires image redaction for demo.

---

## Phase 14 — Fine-Tuning & Model Distillation

- LoRA/QLoRA fine-tuning of Qwen2.5 or equivalent on synthetic sanitizer/category data
- Evaluation against Phase 11B baseline (74% category accuracy, 26% AI output rejection rate)
- Teacher-student distillation pipeline (DeepSeek → smaller local model) — separate workstream

**Status**: Phase 11C preparation started. Full fine-tuning requires:
1. Training dataset of 300–500 synthetic pairs (Phase 11C ready)
2. Confirmed prompt-only ceiling metrics (Phase 11B complete)
3. Model selection / quantization decision

---

## Post-MVP Nice-to-Haves

| Feature | Rationale | Dependency |
|---------|-----------|------------|
| Push notifications | Faster user response | WebSocket / Firebase integration |
| WebSocket real-time chat | Better chat UX than polling | Infrastructure upgrade |
| Google OAuth | Easier login | Auth provider registration |
| Native mobile app (React Native / Flutter) | Better campus UX | API stability, team bandwidth |
| vLLM inference | Higher throughput than Ollama | Server GPU availability |
| Semantic matching recall tuning | Improve match quality | Production feedback data |
| Zalo integration | Vietnamese user convenience | Third-party API review |
| Full real-time socket architecture | Replace polling for all features | Large infra change |
