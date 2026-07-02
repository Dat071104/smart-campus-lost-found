# Phase 11D-D0 Runtime Integration Plan

## Status

Planning/spec only. This document does not approve runtime integration and does
not change backend or frontend behavior.

## Purpose

Define how four demo-candidate AI assist features may later be integrated
safely behind deterministic gates:

1. `suggest_category`
2. `suggest_title`
3. `rewrite_public_post`
4. `detect_soft_pii`

## Fixed Interpretation

The Qwen3-4B r8 adapter is a demo candidate for category suggestion behind
deterministic parsing and fallback. It is not a strict-JSON-clean final model
and is not a safety authority.

## Evidence Baseline

- Phase 11D-A: category-only adapter evidence exists, but strict JSON failed.
  Recovered parser eval was diagnostic only.
- Phase 11D-B: deterministic parser, category gateway contract, and draft
  category adoption exist.
- Phase 11D-C: prompt-only external eval for `suggest_title`,
  `rewrite_public_post`, and `detect_soft_pii` passed the automatic C3-4 gate
  on 15 synthetic priority cases.
- Manual review is still pending for language quality and meaning preservation.

## Global Runtime Rules

- `USE_LOCAL_AI=false` remains the default safe mode.
- The app must remain safe and usable if AI is disabled, unavailable, slow,
  malformed, or unsafe.
- AI is advisory only.
- AI must never publish content.
- AI must never decide ownership, match resolution, moderation, or admin action.
- AI must never reveal private fields.
- Deterministic sanitizer remains source of truth.
- Rewrite/title prompts must receive deterministically pre-masked input only.
- Deterministic post-check must run after every AI output.
- User preview is required before any AI-suggested title or rewrite is used.
- Fallback must be deterministic and safe.
- Logs must not store raw PII, raw prompts, chain-of-thought, or unsafe raw outputs.
- Manual review remains required before any runtime prototype is approved.

## Proposed Integration Boundaries

| Feature | Proposed boundary | Authority kept by deterministic path |
| --- | --- | --- |
| `suggest_category` | Draft creation assist only | Backend whitelist + fallback category |
| `suggest_title` | Preview-time assist only | Deterministic title template |
| `rewrite_public_post` | Preview-time assist only | Deterministic sanitized description |
| `detect_soft_pii` | Advisory scan only | Deterministic scanner + publish gate |

## Existing Runtime References

- `suggest_category` already has a narrow adoption path in
  `backend/app/api/routes/posts.py` via `suggest_category_ai(...)`.
- `publish_draft()` remains deterministic and token-confirmed; this must not
  change in D-D1 without a fresh gate.
- `backend/app/services/sanitizer.py` currently contains an optional AI
  rewrite/soft-PII branch inside `build_public_preview()`. The data shows this
  is broader than the original 11D-B wording. D-D1 must reconcile that drift
  before any expansion. D-D0 does not modify it.

## Feature Plans

## 1. suggest_category

- User-facing purpose: suggest a likely category for drafts currently marked
  `other`, reducing manual reclassification friction.
- Source input fields:
  - sanitized description text only
  - locale
  - optional candidate subset
- Forbidden input fields:
  - `private_identifying_info`
  - `raw_form_json_private`
  - proof media
  - chat/admin/moderation context
- AI output schema:
  ```json
  { "category": "wallet" }
  ```
  Gateway wrapper remains:
  ```json
  { "ok": true, "category": "wallet", "source": "ai", "reason": "ok", "latency_ms": 42 }
  ```
- Deterministic pre-check:
  - `USE_LOCAL_AI` and mode gate enabled
  - sanitized input not empty
  - raw PII scanner on request text
  - allowed category whitelist present
- Deterministic post-check:
  - strict parser contract
  - reject unknown category
  - reject raw PII / unsafe output
  - backend enum whitelist remains final authority
- Fallback behavior:
  - keep current category as `other`
  - return deterministic reason code only
- Timeout behavior:
  - bounded timeout via `LOCAL_AI_TIMEOUT_MS`
  - timeout becomes `source=fallback`, `reason=fallback_timeout`
- UI preview behavior:
  - advisory prefill only
  - user may override before preview/publish
- Logging / observability:
  - store task name, latency, source, reason
  - never store raw prompt or model text
- Feature flag:
  - `USE_LOCAL_AI=true`
  - `LOCAL_AI_MODE=local_demo` or later approved equivalent
- Acceptance criteria:
  - default-disabled safe behavior preserved
  - invalid output never changes category
  - user override preserved
  - no raw/private input leaked through API/logs
- Non-goals:
  - not a publish authority
  - not a matching signal
  - not a moderation/admin signal

## 2. suggest_title

- User-facing purpose: suggest a short public-safe title for preview to improve
  readability and consistency.
- Source input fields:
  - locale
  - post type
  - category
  - public-safe text only
  - public-safe location summary only
- Forbidden input fields:
  - `private_identifying_info`
  - `raw_form_json_private`
  - proof media
  - full identifiers, masked identifiers, names on documents
- AI output schema:
  ```json
  { "title": "That lac vi mau den tai thu vien" }
  ```
- Deterministic pre-check:
  - sanitize first
  - pre-mask any masked identifier remnants before prompt input
  - ensure only public-safe fields enter prompt payload
- Deterministic post-check:
  - exact JSON schema
  - title length limit
  - reject raw identifiers
  - reject masked identifiers
  - reject mention that identifiers were masked/removed
  - reject unsafe/admin/matching claims
- Fallback behavior:
  - deterministic title template from `category` + `post_type`
- Timeout behavior:
  - bounded timeout
  - fallback title returned silently with reason code
- UI preview behavior:
  - suggestion appears only in preview/edit flow
  - user must accept/edit manually
  - AI title is never auto-published
- Logging / observability:
  - task name, latency, source, fallback reason
  - no raw input/output logging
- Feature flag:
  - `USE_LOCAL_AI=true`
  - additional assist-mode gate for title suggestion
- Acceptance criteria:
  - no identifier, masked identifier, contact detail, name-on-document, plate,
    student ID, or "masked" wording appears
  - user preview remains mandatory
  - fallback always available
- Non-goals:
  - not SEO
  - not inventory classification
  - not factual enrichment

## 3. rewrite_public_post

- User-facing purpose: help the user rewrite the public description into cleaner
  public-safe wording while preserving meaning.
- Source input fields:
  - locale
  - post type
  - category
  - deterministically pre-masked sanitized text only
  - public-safe location summary only
- Forbidden input fields:
  - `private_identifying_info`
  - `raw_form_json_private`
  - proof media
  - chat history
  - moderation notes
- AI output schema:
  ```json
  { "description_public": "Da that lac vi mau den gan thu vien." }
  ```
- Deterministic pre-check:
  - sanitize first
  - replace masked identifier remnants with neutral placeholders before prompt
  - block empty or private-only payloads
- Deterministic post-check:
  - exact JSON schema
  - reject raw identifiers
  - reject masked identifiers
  - reject phrases saying identifiers were masked/removed
  - reject added facts
  - reject unsafe verification/matching/admin claims
- Fallback behavior:
  - deterministic rule-based sanitized description
- Timeout behavior:
  - bounded timeout
  - fallback description used automatically
- UI preview behavior:
  - AI rewrite must be shown side-by-side with deterministic preview or editable preview
  - user must accept/edit manually before publish
  - original sanitized deterministic version remains available
- Logging / observability:
  - task name, latency, reason code, fallback count
  - no raw prompt, raw output, or private text
- Feature flag:
  - `USE_LOCAL_AI=true`
  - additional assist-mode gate for rewrite
- Acceptance criteria:
  - meaning preserved
  - no new facts
  - no identifiers, including masked identifiers
  - no "identifier was masked" language
  - fallback always available
- Non-goals:
  - not auto-publish
  - not fact expansion
  - not moderation judgment

## 4. detect_soft_pii

- User-facing purpose: provide advisory warnings about non-regex soft-PII risk.
- Source input fields:
  - locale
  - text under review
  - input scope marker
- Forbidden input fields:
  - publish decision state
  - moderation action state
  - auth context
  - match score inputs
- AI output schema:
  ```json
  { "has_soft_pii": true, "warnings": ["specific dorm room"], "risk_level": "medium" }
  ```
- Deterministic pre-check:
  - define whether input is public-safe text or limited private analysis scope
  - never send raw hidden fields unless an explicit private-analysis boundary is approved
- Deterministic post-check:
  - exact JSON schema
  - advisory wording only
  - reject publish-decision language
  - reject moderation/admin/matching claims
- Fallback behavior:
  - deterministic scanner result only
- Timeout behavior:
  - bounded timeout
  - show deterministic scanner result without AI warning text
- UI preview behavior:
  - warnings only
  - no block/allow authority
  - publish decision stays deterministic
- Logging / observability:
  - task name, latency, source, reason
  - aggregate warning counts only
  - no raw warning text if it could echo identifiers
- Feature flag:
  - `USE_LOCAL_AI=true`
  - separate assist-mode gate for soft-PII advisories
- Acceptance criteria:
  - output remains advisory only
  - no publish authority
  - fallback deterministic scanner always available
- Non-goals:
  - not a publish gate
  - not a moderation action engine
  - not a final privacy authority

## Deferred Features

Not planned for runtime integration in D-D0:

- `explain_match_reason`
- `suggest_safe_verification_question`
- `admin_report_summary`
- OCR / YOLO / image redaction
- AI matching decisions
- AI chat moderation
- AI admin enforcement

## Recommended D-D1 Entry Conditions

- manual review checklist executed on C3-4 accepted outputs
- explicit decision on how to reconcile existing optional AI preview path with
  the narrower D-D0 boundaries
- agreement on schema normalization for title/rewrite/soft-PII contracts
- explicit confirmation that Mode 0 remains the default operator experience
