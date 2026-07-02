# Phase 11D-D0 Demo Flow

## Status

Planning/spec only. This flow describes future guarded behavior and does not
change the current app.

## Demo Modes

## Mode 0 - Core Safe Mode

- `USE_LOCAL_AI=false`
- `LOCAL_AI_MODE=disabled`
- no AI dependency
- deterministic sanitizer/fallback only
- app remains fully usable

Expected behavior:

- draft creation works
- preview/publish works
- category remains user/backend controlled without AI assistance
- title and description come from deterministic preview logic only
- no AI warnings or suggestions are required

## Mode 1 - AI Demo Assist Mode

- `USE_LOCAL_AI=true`
- local mode is explicitly enabled for guarded assist behavior
- AI suggestions may appear for:
  - `suggest_category`
  - `suggest_title`
  - `rewrite_public_post`
  - `detect_soft_pii`
- all outputs still pass deterministic gates
- user preview remains required
- AI never self-publishes

## Proposed User Journey

## A. Draft Creation

1. User creates or edits a draft.
2. Deterministic validation runs first.
3. If category is `other` and assist mode is enabled:
   - send sanitized description through category gateway
   - accept only strict parser success
   - otherwise keep deterministic category
4. User may override any suggested category.

## B. Preview Generation

1. Deterministic sanitizer builds the safe baseline preview.
2. In Mode 1 only, title/rewrite assist may run on pre-masked public-safe input.
3. Deterministic post-check validates returned title/rewrite payloads.
4. On any failure, timeout, malformed output, or unsafe output:
   - hide or discard the AI suggestion
   - continue with deterministic preview

## C. Soft-PII Advisory

1. In Mode 1 only, the app may request a soft-PII advisory result.
2. Advisory output is shown as warnings or a risk level only.
3. Advisory output must not decide publish, moderation, or matching.
4. Deterministic scanner remains the authority.

## D. User Review Step

1. User sees deterministic preview and any optional accepted AI suggestions.
2. User can:
   - accept a suggestion
   - edit it manually
   - ignore it
3. The user must still confirm preview before publish.

## E. Publish Step

1. Deterministic publish token and confirmation rules remain unchanged.
2. AI is not a publish authority.
3. If no safe AI suggestion survives, the deterministic preview is still enough
   to continue.

## Failure Handling Matrix

| Condition | Mode 0 behavior | Mode 1 behavior |
| --- | --- | --- |
| AI disabled | Normal deterministic flow | Same as Mode 0 |
| AI unavailable | N/A | Deterministic fallback |
| AI timeout | N/A | Deterministic fallback |
| Malformed output | N/A | Reject and fallback |
| Unsafe output | N/A | Reject and fallback |
| Masked identifier echo | N/A | Reject and fallback |

## Demo Value Without Overclaiming

- `suggest_category`: reduces manual friction for ambiguous drafts
- `suggest_title`: improves preview readability
- `rewrite_public_post`: offers cleaner public wording
- `detect_soft_pii`: provides advisory warning context

What the flow does not claim:

- no automatic safe publish decision
- no ownership decision
- no match approval
- no moderation enforcement
- no private-field exposure

## D-D1 Flow Preconditions

- manual review checklist completed or explicitly scheduled
- safety-gates doc accepted
- product copy stays honest: "AI suggestions" not "AI-approved safe content"
- reconciliation plan exists for the current optional AI path in
  `build_public_preview()`
