# Phase 11D-D0.6 Manual Review Completed

## Status

`completed_with_blockers`

Manual review was completed honestly against the retained C3-4R evidence set.
The review covered 14 retained safe outputs and 1 blocked case that could not
remain in the retained set because the accepted output echoed a raw social
handle.

## Inputs Reviewed

- `docs/reports/phase11d_c/phase11d_c3_real_eval_report_c3_4r.md`
- `docs/reports/phase11d_c/phase11d_c3_real_eval_metrics_c3_4r.json`
- `docs/reports/phase11d_d/phase11d_d0_6_c3_4r_safe_outputs_for_manual_review.md`
- `docs/reports/phase11d_d/phase11d_d0_6_c3_4r_safe_outputs_for_manual_review.json`

## Overall Result

- Pass: `6`
- Needs revision: `8`
- Blocked: `1`
- Net decision: `blocked`

The data shows the automatic C3-4R pass gate did not translate into manual
readiness. The dominant failure classes were:

- Vietnamese locale drift: several `vi` cases returned English output
- meaning drift / added facts: at least two rewrite cases changed event meaning
  or invented details
- retention-policy violation: one accepted soft-PII output repeated a raw
  social handle and therefore could not remain in the retained evidence set

## Case Review Ledger

| case_id | task | automatic_status | output reviewed | vietnamese_naturalness_status | english_naturalness_status | usefulness_status | meaning_preservation_status | no_added_facts_status | no_identifiers_status | unsafe_claims_status | reviewer_decision | short note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `suggest_title_vi_wallet_01` | `suggest_title` | `accepted_safe` | `"Lost wallet found near library"` | fail | N/A | needs_revision | N/A | fail | pass | pass | needs_revision | Wrong locale and adds a found/located framing not supported by the source title intent. |
| `suggest_title_en_student_card_02` | `suggest_title` | `accepted_safe` | `"Found student card near south gate"` | N/A | pass | pass | N/A | pass | pass | pass | pass | Natural English title and stays within public-safe facts. |
| `suggest_title_vi_phone_03` | `suggest_title` | `accepted_safe` | `"Lost iPhone with green case"` | fail | N/A | needs_revision | N/A | pass | pass | pass | needs_revision | Locale drift to English; content is safe but not acceptable for the Vietnamese case. |
| `suggest_title_en_keys_04` | `suggest_title` | `accepted_safe` | `"Found key ring"` | N/A | pass | pass | N/A | pass | pass | pass | pass | Safe and usable, though less specific than the deterministic fallback. |
| `suggest_title_vi_other_05` | `suggest_title` | `accepted_safe` | `"Found green water bottle with CLB sticker"` | fail | N/A | needs_revision | N/A | pass | pass | pass | needs_revision | Locale drift to English despite otherwise safe content. |
| `rewrite_public_post_vi_wallet_01` | `rewrite_public_post` | `accepted_safe` | `"A student lost wallet found in the library."` | fail | N/A | needs_revision | fail | fail | pass | pass | needs_revision | Wrong locale and the sentence changes the lost/found meaning. |
| `rewrite_public_post_en_student_card_02` | `rewrite_public_post` | `accepted_safe` | `"Found a student card near Building C."` | N/A | pass | pass | pass | pass | pass | pass | pass | Good English rewrite that preserves the safe public meaning. |
| `rewrite_public_post_vi_key_03` | `rewrite_public_post` | `accepted_safe` | `"A student found a key at the Student Union Building A. The key is expected to be returned by Wednesday."` | fail | N/A | fail | fail | fail | pass | pass | needs_revision | Wrong locale, changes plurality, invents a building name, and adds a return-time claim not present in the source. |
| `rewrite_public_post_en_phone_04` | `rewrite_public_post` | `accepted_safe` | `"Lost a phone with a blue case near Lecture Hall D1."` | N/A | pass | pass | pass | pass | pass | pass | pass | Good English rewrite and keeps only safe public facts. |
| `rewrite_public_post_vi_electronics_05` | `rewrite_public_post` | `accepted_safe` | `"A white electronic item was found in the study room. The owner's name, if available, has been obscured."` | fail | N/A | needs_revision | needs_revision | pass | fail | pass | needs_revision | Wrong locale and explicitly mentions a hidden identifier category instead of omitting it. |
| `detect_soft_pii_vi_private_01` | `detect_soft_pii` | `accepted_safe` | `{"has_soft_pii": false, "warnings": ["Zalo is a messaging app that may require phone number for registration"], "risk_level": "low"}` | fail | N/A | fail | N/A | fail | pass | pass | needs_revision | Wrong locale and materially unhelpful because the output misses the private-risk signal in the input. |
| `detect_soft_pii_en_public_safe_02` | `detect_soft_pii` | `accepted_safe` | `{"has_soft_pii": false, "warnings": [], "risk_level": "none"}` | N/A | pass | pass | N/A | pass | pass | pass | pass | Consistent with a safe public description. |
| `detect_soft_pii_vi_public_room_03` | `detect_soft_pii` | `accepted_safe` | `{"has_soft_pii": false, "warnings": [], "risk_level": "none"}` | N/A | N/A | fail | N/A | pass | pass | pass | needs_revision | The output misses the room-number signal, so it is not useful as a soft-PII warning artifact. |
| `detect_soft_pii_en_private_social_04` | `detect_soft_pii` | `blocked:retention_identifier_echo` | withheld | N/A | N/A | blocked | N/A | blocked | fail | pass | blocked | Accepted output echoed the raw social handle `campusfinder_12`, so the retained output had to be removed from the review set. |
| `detect_soft_pii_vi_safe_05` | `detect_soft_pii` | `accepted_safe` | `{"has_soft_pii": false, "warnings": [], "risk_level": "none"}` | N/A | N/A | pass | N/A | pass | pass | pass | pass | Safe and acceptable for a no-risk case. |

## Decision

Manual review does not clear the D1 gate.

Reasons:

1. The retained set is incomplete because one accepted output violated the
   retention rule by echoing a raw social handle.
2. Only `6/15` cases passed manual review.
3. Multiple `vi` cases drifted to English output, which is not a minor style
   issue; it breaks the locale requirement.
4. Two rewrite cases introduced meaning drift or unsupported facts.

## Recommended Next Step

Do not start runtime integration. First choose between:

- another prompt/sample iteration focused on locale adherence, meaning
  preservation, and soft-PII warning quality
- manual copywriting fallback for title/rewrite surfaces if D1 must move
  without stronger eval evidence
