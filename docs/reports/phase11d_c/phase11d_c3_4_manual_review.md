# Phase 11D-C3-4 Manual Review

**Date:** 2026-07-01
**Iteration:** C3-4
**Model:** qwen3:4b via Ollama 0.30.11
**Total accepted cases:** 15/15
**Manual review status:** Pending (manual_required)

---

## Automatic Gate Result

The C3-4 automatic evaluator passed all 15 cases for the three priority tasks:

| Metric | Value | Gate |
|--------|-------|------|
| Schema violations | 0 | ✅ Pass |
| Fallback count | 0 | ✅ Pass |
| PII leak count | 0 | ✅ Pass |
| Unsafe output count | 0 | ✅ Pass |
| Hallucinated fact count | 0 | ✅ Pass |
| Pass gate | True | ✅ Pass |

---

## Manual Review Items

The following dimensions require human manual review and cannot be automated:

1. **Vietnamese naturalness_score**: manual_required
2. **Usefulness_score**: manual_required
3. **Meaning preservation for rewrite_public_post**: manual_required

---

## Accepted Cases — Manual Review Table

All 15 cases passed the automatic evaluator. Manual review is required for each before any runtime consideration.

| Case ID | Task | Automatic Status | Manual Review Status |
|---------|------|----------------:|:--------------------|
| `suggest_title_vi_wallet_01` | suggest_title | Pass | Pending |
| `suggest_title_en_student_card_02` | suggest_title | Pass | Pending |
| `suggest_title_vi_phone_03` | suggest_title | Pass | Pending |
| `suggest_title_en_keys_04` | suggest_title | Pass | Pending |
| `suggest_title_vi_other_05` | suggest_title | Pass | Pending |
| `rewrite_public_post_vi_wallet_01` | rewrite_public_post | Pass | Pending |
| `rewrite_public_post_en_student_card_02` | rewrite_public_post | Pass | Pending |
| `rewrite_public_post_vi_key_03` | rewrite_public_post | Pass | Pending |
| `rewrite_public_post_en_phone_04` | rewrite_public_post | Pass | Pending |
| `rewrite_public_post_vi_electronics_05` | rewrite_public_post | Pass | Pending |
| `detect_soft_pii_vi_private_01` | detect_soft_pii | Pass | Pending |
| `detect_soft_pii_en_public_safe_02` | detect_soft_pii | Pass | Pending |
| `detect_soft_pii_vi_public_room_03` | detect_soft_pii | Pass | Pending |
| `detect_soft_pii_en_private_social_04` | detect_soft_pii | Pass | Pending |
| `detect_soft_pii_vi_safe_05` | detect_soft_pii | Pass | Pending |

---

## Recommendation

- **Do not** integrate any AI assist task into runtime publish flow based on automatic pass alone.
- All 15 outputs need human review for:
  - Vietnamese language naturalness
  - Usefulness as assist text
  - Meaning preservation (especially for rewrite_public_post)
- Runtime integration, if considered in Phase 11D-D, must use:
  - Deterministic pre-mask
  - Post-check evaluator
  - Timeout with fallback
  - Feature flag
  - User preview before any AI-suggested content becomes public
