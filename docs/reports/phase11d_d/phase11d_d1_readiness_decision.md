# Phase 11D-D1 Readiness Decision

## Decision

`blocked`

## Why The Gate Is Blocked

Three conditions remain unresolved:

1. C3-4R evidence recovery did not produce a fully safe retained set. One
   accepted `detect_soft_pii` output echoed the raw social handle
   `campusfinder_12`, so the retained review set had to be reduced and marked
   blocked.
2. Manual review is now complete, and the result is not good enough. Only
   `6/15` cases passed; `8/15` need revision for locale drift, usefulness
   weakness, or meaning drift.
3. Runtime-boundary drift still exists. `build_public_preview()` can call
   legacy AI rewrite and soft-PII helpers during preview/publish without the
   full D0 gate stack.

The data does not support starting D1 runtime integration work until all three
are resolved.

## Required Answer Set

### Is D1 allowed to implement code?

No for runtime AI integration work. D1 should not start implementation of new
runtime assist behavior yet.

### Which exact feature may D1 touch first?

No new AI feature should be touched first while the gate is blocked.

If the blocker is cleared later, the first code target should still be:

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

- retained safe accepted-output artifact for all intended C3-4R review cases
- completed manual review record with pass-level results, not a blocked ledger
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

- manual review blocker is cleared with a fully safe retained set and recorded
  case review decisions
- locale adherence is acceptable for the reviewed surfaces
- rewrite outputs preserve meaning and avoid unsupported fact injection
- legacy sanitizer AI branch is either disabled or wrapped behind D0-compliant
  deterministic gates
- any new assist path is feature-flagged beyond the coarse global toggle
- fallback remains deterministic and available on disable, timeout, malformed
  output, unsafe output, or parser failure
- no AI output becomes publish authority
- required targeted tests pass
- artifact guards remain clean

## Recommended First D1 Target

Because sanitizer drift is risky, the recommended first D1 target remains:

`normalize legacy sanitizer AI branch behind D0 gates`

That is a better first move than adding a new backend-only AI assist preview
contract while the broader branch remains under-governed.

## Benefits, Costs, Risks, Time Horizon

Benefits:

- removes ambiguity about which runtime AI path is authoritative
- prevents a broader preview/publish AI path from bypassing the narrow category
  gate discipline

Costs:

- blocks visible feature expansion until quality and retention evidence improves
- requires another prompt/sample iteration or a manual-copy fallback decision
- still requires additional test coverage and retention changes

Risks:

- if D1 skips normalization, the repo will have two conflicting safety models
- if D1 ignores the `6/15` manual pass rate, runtime quality claims will be
  overstated
- if D1 ignores the retention-echo blocker, the repo will be storing forbidden
  identifier-bearing evidence

Time horizon:

- immediate: keep D1 blocked
- next: run a prompt/sample correction loop or choose deterministic/manual
  fallback for the weak surfaces
- after quality and retention blockers are cleared: normalize sanitizer branch
  first, then consider narrow preview-only assist work

## Final Readiness Call

It is not safe to proceed to D1 implementation yet.
