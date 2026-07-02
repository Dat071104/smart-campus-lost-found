# Phase 11D-D0.5 Runtime Drift Audit

## Status

Review and audit only. No runtime code was changed in this task.

## Baseline

The approved D0 framing is narrow:

- `suggest_category` may operate as advisory draft assist behind deterministic
  parsing and fallback.
- `suggest_title`, `rewrite_public_post`, and `detect_soft_pii` are planning
  candidates only and require deterministic pre-mask, deterministic post-check,
  timeout/fallback, preview-only exposure, and manual review evidence.
- The Qwen3-4B r8 adapter is a demo candidate. It is not a strict-JSON-clean
  final model and is not a safety authority.

## Summary Decision

The data shows runtime-boundary drift is real. The repo contains:

- one relatively narrow category-only gateway aligned with D0 intent
- one broader legacy sanitizer path that can call AI during preview/publish
  without the full D0 gate stack

D1 must not treat the broader sanitizer branch as approved precedent.

## Path Audit

| file/function | current behavior | can call AI at runtime | deterministic pre-mask | deterministic post-check | timeout/fallback | logs raw text/output | exposes AI output to user/public response | matches D0 gate | decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `backend/app/services/sanitizer.py::build_public_preview()` rewrite branch | Sanitizes description, then if local AI is available it requests `rewrite_public_post(...)` and may replace the deterministic description with the AI rewrite. | Yes | Partial only. `sanitize_text(...)` runs first, but there is no D0-style masked-fragment neutralization before prompt input. | Partial only. It rejects raw PII via `contains_raw_pii(...)`, but it has no strict schema gate, masked-ID gate, unsafe-language gate, or added-fact check. | Partial only. Runtime errors and `None` fall back to deterministic text, but there is no contract-level reason code or per-feature gate. | No direct raw prompt/output logging found, but exception logging is coarse and not contract-scoped. | Yes. Accepted AI rewrite becomes preview/publish output. | No | disable until D1 |
| `backend/app/services/sanitizer.py::build_public_preview()` soft-PII branch | After an AI rewrite passes the regex check, it calls `detect_soft_pii(...)` and accepts the rewrite only if the model says `contains_pii=false`. | Yes | No dedicated pre-mask for this branch beyond the earlier sanitize step. | No deterministic post-check. The accept/reject decision depends on model output rather than a repo-owned scanner. | Partial only. If the call fails or returns `None`, the deterministic sanitized text survives. | No direct raw prompt/output logging found. | Yes. This branch gates whether AI rewrite is surfaced in preview/publish. | No | disable until D1 |
| `backend/app/services/local_ai.py::LocalAIGateway` legacy helpers | Provides direct helpers for `rewrite_public_post`, `detect_soft_pii`, and `suggest_category` using freeform prompts and ad hoc JSON parsing. Rewrite expects `rewritten_text`; soft-PII expects `contains_pii` and `pii_items`; category expects `category`. | Yes | No D0 pre-mask layer is implemented here. | Partial and inconsistent. Rewrite and soft-PII do not enforce exact-key schemas or wrapper stripping. Category validates allowed values but lacks the newer parser contract. | Yes, via request timeout and `None` fallback in callers, but no unified contract result wrapper except in category's caller path elsewhere. | No direct raw prompt/output logging found. | Yes for rewrite/soft-PII through sanitizer callers; possible for category if called directly elsewhere. | No | wrap in D1 |
| `backend/app/services/local_ai_category_gateway.py::suggest_category_ai()` | Accepts sanitized text, rejects raw PII, builds a constrained prompt, calls AI with bounded timeout, parses raw output through a strict parser, and falls back closed. | Yes | Yes for the current scope. It requires sanitized text and refuses raw-PII-bearing input. | Yes. Strict parse contract, raw PII scan on output, whitelist check, closed fallback reasons. | Yes. Timeout and client errors become deterministic fallback result codes. | No raw prompt/output logging found; logs reason/latency/source only. | No direct public-text exposure. It only influences draft category selection. | Yes, with the caveat that it still relies on global rather than per-feature flags. | keep as-is |
| `backend/app/api/routes/posts.py::_resolve_category_for_draft()` | Uses AI only when the draft category is `other`, AI is enabled, and sanitized description exists. It adopts only mapped enum values and otherwise keeps the original category. | Yes | Yes. It passes `sanitize_text(payload.description)` to the gateway and never sends `private_identifying_info` or `raw_form_json_private`. | Yes through the gateway result contract and enum remap check. | Yes. Exceptions fail closed and keep `other`. | No raw text/output logging found. | Indirect only. It changes draft category, not public preview text. | Yes, within the narrow category-only scope. | keep as-is |
| `backend/app/core/config.py::Settings` local AI flags and modes | Exposes global `USE_LOCAL_AI`, shared mode, model, URL, and timeout settings for all local AI paths. | Indirect only | N/A | N/A | Config exists for timeout values, but rewrite path uses `LOCAL_AI_TIMEOUT` while category path uses `LOCAL_AI_TIMEOUT_MS`. | N/A | Indirect only | Partial only. D0 expects feature-specific or assist-specific gating before title/rewrite/soft-PII runtime use. | wrap in D1 |

## Detailed Findings

## 1. `sanitizer.py` is broader than the 11D-B framing

The data shows `build_public_preview()` is not purely deterministic today when
AI is enabled and healthy. It can:

- call AI during preview generation
- call AI again during publish because `publish_draft()` re-runs
  `build_public_preview()`
- surface accepted AI rewrite text in the public preview/public response path

That is broader than a narrow category-only interpretation.

## 2. Legacy helper schemas drift from planned D0 contracts

Current legacy helper keys differ from the planned D0 contracts:

- rewrite: current `rewritten_text`, planned `description_public`
- soft-PII: current `contains_pii` and `pii_items`, planned
  `has_soft_pii`, `warnings`, `risk_level`

The drift matters because schema mismatch increases integration ambiguity and
reduces confidence that post-check behavior is consistent.

## 3. The category gateway is the cleanest approved path

The category gateway already has the core D0 properties:

- deterministic input boundary
- bounded timeout
- strict parser
- closed fallback
- no raw output exposure

That path is not the problem. The problem is broader runtime use outside that
gateway shape.

## 4. Global config is too coarse for D1 expansion

`USE_LOCAL_AI` and `LOCAL_AI_MODE` are enough for the current category gateway,
but they are not precise enough to govern separate title/rewrite/soft-PII
assist surfaces. D1 should not add new AI paths behind only the existing global
toggle.

## Required D1 Normalization Order

1. Decide whether the existing sanitizer AI branch is disabled first or wrapped
   behind the same D0 gates before any new assist path is added.
2. Normalize legacy schema contracts so rewrite and soft-PII cannot bypass
   strict parse/post-check requirements.
3. Add feature-specific gating before exposing any new title/rewrite/soft-PII
   runtime behavior.

## Net Assessment

- Category-only runtime path: acceptable as the current narrow demo candidate
- Sanitizer rewrite/soft-PII runtime path: not acceptable as D0-approved
  precedent
- D1 should start by normalizing the legacy sanitizer AI branch, not by adding a
  brand-new runtime assist surface
