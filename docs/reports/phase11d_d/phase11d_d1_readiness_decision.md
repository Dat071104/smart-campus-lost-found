# Phase 11D-D1 Readiness Decision

## Decision

`blocked`

## Why The Gate Is Blocked

Two conditions remain unresolved:

1. Manual review evidence is missing. The repo retained C3-4 metrics but not
   the 15 accepted outputs needed for naturalness, usefulness, and meaning
   preservation review.
2. Runtime-boundary drift exists. `build_public_preview()` can call legacy AI
   rewrite and soft-PII helpers during preview/publish without the full D0 gate
   stack.

The data does not support starting D1 runtime integration work until both are
resolved.

## Required Answer Set

### Is D1 allowed to implement code?

No for runtime AI integration work. D1 should not start implementation of new
runtime assist behavior yet.

### Which exact feature may D1 touch first?

No new AI feature should be touched first while the gate is blocked.

If the blocker is cleared later, the first code target should be:

- normalize the legacy sanitizer AI branch behind D0 gates before adding any
  new title/rewrite preview contract or endpoint

### Which runtime paths must remain untouched?

Until the blocker is cleared, keep these runtime boundaries untouched:

- `backend/app/services/sanitizer.py` AI rewrite/soft-PII behavior must not be
  expanded
- `backend/app/services/local_ai.py` rewrite and soft-PII helpers must not gain
  new runtime callers
- `backend/app/api/routes/posts.py` publish/preview semantics must remain
  deterministic in authority
- no frontend integration
- no matching/chat/admin/auth/publish authority changes
- no OCR/YOLO/image redaction work
- no database schema changes

### What safety tests must exist before D1 code?

Before D1 runtime code begins, the following evidence and tests must exist:

- retained safe accepted-output artifact for the 15 C3-4 cases
- completed manual review record for those 15 cases
- automated tests for deterministic pre-mask of masked identifiers before any
  rewrite/title prompt input
- automated tests for strict schema rejection on rewrite/title/soft-PII
  contracts
- automated tests for raw PII rejection, masked-identifier rejection, and
  unsafe-language rejection on returned outputs
- automated tests for timeout and fallback behavior on every new assist path
- automated tests proving no raw prompt/raw output/raw PII logging
- automated tests proving preview-only exposure and no AI publish authority

### What acceptance criteria make D1 pass?

D1 passes only if all of the following are true:

- manual review blocker is cleared with retained safe outputs and recorded case
  review decisions
- legacy sanitizer AI branch is either disabled or wrapped behind D0-compliant
  deterministic gates
- any new assist path is feature-flagged beyond the coarse global toggle
- fallback remains deterministic and available on disable, timeout, malformed
  output, unsafe output, or parser failure
- no AI output becomes publish authority
- required targeted tests pass
- artifact guards remain clean

## Recommended First D1 Target

Because sanitizer drift is risky, the recommended first D1 target is:

`normalize legacy sanitizer AI branch behind D0 gates`

That is a better first move than adding a new backend-only AI assist preview
contract while the broader branch remains under-governed.

## Benefits, Costs, Risks, Time Horizon

Benefits:

- removes ambiguity about which runtime AI path is authoritative
- prevents a broader preview/publish AI path from bypassing the narrow category
  gate discipline

Costs:

- slows visible feature expansion because normalization comes before new
  endpoint work
- requires additional test coverage and retention changes

Risks:

- if D1 skips normalization, the repo will have two conflicting safety models
- if D1 skips manual review evidence, any runtime quality claim is unsupported

Time horizon:

- immediate: block new runtime AI implementation
- next: recover or regenerate safe retained manual-review artifacts under
  approved process
- after gate clear: normalize sanitizer branch first, then consider narrow
  preview-only assist work

## Final Readiness Call

It is not safe to proceed to D1 implementation yet.
