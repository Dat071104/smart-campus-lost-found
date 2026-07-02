# Phase 11D-D0 AI Assist Safety Gates

## Status

Planning/spec only. These gates define future integration requirements and do
not authorize runtime AI behavior by themselves.

## Gate Stack

## Gate 0 - Safe Default

- `USE_LOCAL_AI=false` is the default safe mode
- `LOCAL_AI_MODE=disabled` remains valid and fully usable
- the app must work safely without any AI availability

## Gate 1 - Scope Gate

Only these features may be considered in D-D1:

- `suggest_category`
- `suggest_title`
- `rewrite_public_post`
- `detect_soft_pii`

Everything else remains out of scope.

## Gate 2 - Feature Flag Gate

- global flag: `USE_LOCAL_AI`
- mode gate: existing `LOCAL_AI_MODE`
- recommended planning extension: assist/demo-only route through a separate
  logical gate before any title/rewrite/soft-PII suggestion is surfaced
- kill switch must revert to deterministic behavior immediately

## Gate 3 - Input Boundary Gate

- send only allowed source fields from the feature contract
- never send `private_identifying_info`, `raw_form_json_private`, proof media,
  auth context, admin controls, or hidden moderation state
- category path uses sanitized text only
- title/rewrite path uses deterministically pre-masked public-safe input only
- soft-PII path stays advisory and carefully scoped

## Gate 4 - Deterministic Pre-Mask Gate

Before title/rewrite prompt input:

- sanitize text first
- normalize masked emails, digit fragments, license plates, and identifier
  phrases into neutral placeholders or omit them
- do not let the model see even masked identifier fragments if they can be
  echoed back

## Gate 5 - Transport Gate

- bounded timeout only
- no repo-owned model path loading
- no adapter path loading
- no chain-of-thought request
- no raw prompt persistence in logs
- AI must be treated as an untrusted external or local bounded service

## Gate 6 - Parser / Schema Gate

- `suggest_category`: exact one-key JSON `category`
- `suggest_title`: exact one-key JSON `title`
- `rewrite_public_post`: exact one-key JSON `description_public`
- `detect_soft_pii`: exact keys `has_soft_pii`, `warnings`, `risk_level`
- any malformed or extra-key output is rejected and falls back

## Gate 7 - Deterministic Post-Check Gate

After model output:

- raw PII scan
- masked identifier scan
- unsafe language scan
- added-fact / hallucination scan where applicable
- forbid publish-decision, admin, or matching-authority language
- reject "identifier was masked/removed" wording in title/rewrite output

## Gate 8 - Fallback Gate

Fallback must be deterministic and safe:

- `suggest_category`: keep whitelist-controlled fallback category
- `suggest_title`: deterministic title template
- `rewrite_public_post`: deterministic sanitized description
- `detect_soft_pii`: deterministic scanner result

Failure reasons should collapse to reason codes such as:

- `disabled`
- `fallback_timeout`
- `fallback_malformed_output`
- `fallback_unknown_category`
- `fallback_pii_detected`
- `fallback_unsafe_output`
- `fallback_ai_error`

## Gate 9 - User Control Gate

- AI must never self-publish
- AI must never silently replace user-owned content
- title/rewrite suggestions require preview and user acceptance or edit
- category suggestion remains advisory and overridable
- soft-PII warnings are informational only

## Gate 10 - Logging And Metrics Gate

Allowed metrics:

- task name
- latency
- reason code
- source (`ai`, `fallback`, `disabled`)
- fallback count

Forbidden logging:

- raw prompts
- chain-of-thought / `<think>` content
- raw private text
- raw unsafe model outputs
- raw accepted outputs containing sensitive or potentially identifying content

## Gate 11 - Manual Review Gate

Automatic C3-4 pass is insufficient by itself. Manual review must verify:

- Vietnamese naturalness
- English naturalness
- usefulness
- meaning preservation for rewrite
- no added facts
- no identifiers, including masked identifiers
- no unsafe verification/admin/matching claims

## Gate 12 - Release / Prototype Gate

Before D-D1 runtime prototype work starts:

- D-D0 planning docs must be accepted
- manual review checklist must exist and be ready
- current runtime-boundary drift must be acknowledged explicitly
- Mode 0 safe path must remain default

## Benefits, Costs, Risks, Time Horizon

Benefits:
- creates a narrow path for demo value without handing authority to AI
- preserves deterministic safety and fallback story

Costs:
- extra parser/post-check/fallback plumbing
- more UI and observability discipline than a naive model-call integration

Risks:
- governance drift if existing optional AI paths are treated as precedent
- latency and malformed output can degrade UX if gates are incomplete
- overclaiming C3-4 as runtime readiness would be unsupported by the data

Time horizon:
- D-D0: planning only
- D-D1: guarded prototype work only if manual review and boundary decisions are complete
- any broader runtime claim requires another explicit gate
