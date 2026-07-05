# Phase 13S-B — Match SLA Report (≤ 3 min, both directions)

## Interpretation

"Match within ≤ 3 minutes" is a **maximum SLA**, not a minimum delay to
implement. There is no scheduler, queue, or cooldown in this codebase for
candidate generation — `MatchingService.run_candidate_generation` (see
`backend/app/services/matching.py:314`) is plain synchronous Python that
queries, scores, and persists `MatchCandidate` rows in the same
request/response cycle. Given that, "prove ≤3 min" reduces to: measure the
actual wall-clock time of that call and show it is trivially inside the
budget, in both post orderings (LOST-then-FOUND and FOUND-then-LOST).

### Correction to an assumption in the phase brief

The brief assumed candidate generation "runs IMMEDIATELY on post creation...
called from the posts route." That is not accurate for the current code:
matching is **not** auto-triggered by `POST /api/v1/posts/drafts/{id}/publish`.
It only runs when the post owner calls the dedicated endpoint
`POST /api/v1/posts/{post_id}/match-candidates/run`
(`backend/app/api/routes/posts.py:498-527`), which is what the existing
`test_phase6.py` matching suite already exercises. This does not change the
SLA conclusion — that endpoint is still synchronous, still instant, and
still callable by either side within seconds of the second post existing —
but the "≤3 min" clock in this codebase practically starts at "the owner
opens their post and triggers a candidate check," not at "post creation
event." This test suite times the `run` call itself, which is the only
piece of matching work with a duration to measure.

## What was proven

`backend/app/tests/test_phase13s_b_match_sla.py` (new, 4 tests):

1. **Forward** (`test_forward_lost_then_found_candidate_within_sla`) — create
   a LOST post, then a matching FOUND post from a second user, then time the
   `match-candidates/run` call for the new FOUND post. Asserts the candidate
   (pointing at the earlier LOST post) exists afterward, and that the call
   took **< 3000ms** (a much tighter bound than the 3-minute/180000ms
   contractual ceiling, chosen so the test would actually catch a regression).
2. **Reverse** (`test_reverse_found_exists_then_lost_matches_it`) — a FOUND
   post already exists; a LOST post is created afterward by a different user;
   running candidate generation for the *new* LOST post finds the
   *pre-existing* FOUND post. Proves order-independence — the SLA holds
   regardless of which side (lost-finder or found-holder) posts second.
3. **Non-match negative** (`test_unrelated_post_does_not_produce_spurious_candidate`) —
   an unrelated post (different category, location, time window, no keyword
   overlap) does not appear as a candidate. This guards tests 1–2 against
   false positives from generic scoring noise.
4. **Privacy** (`test_candidate_response_has_no_private_field_leak`) — posts
   carry real-looking PII (phone, email, a private note with a student ID) in
   `private_identifying_info` / `raw_form_json_private`; the
   `match-candidates` list response (raw JSON text) is asserted to contain
   none of `description_private`, `raw_form_json_private`,
   `private_identifying_info`, or any of the raw PII values. Also checked the
   `MatchCandidate.score_breakdown_json` DB row directly — every value is
   numeric (int/float), never a string that could carry leaked PII.

## Measured SLA (actual wall-clock, in-process)

```
[phase13s_b] forward run elapsed_ms=13.74
[phase13s_b] reverse run elapsed_ms=12.03
```

(Numbers vary slightly run to run — low-teens milliseconds, consistently;
first run of the session measured 16.63ms / 12.24ms.) Both are **~13,000x**
inside the 180,000ms (3 min) SLA ceiling, and comfortably inside the tighter
3000ms assertion used in the test itself.

## Commands run

```powershell
# Deferred regression (step 1, required before starting this phase)
docker compose -f infra/docker-compose.yml exec backend python -m pytest `
  app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -q
# -> 18 passed

# New SLA suite alone
docker compose -f infra/docker-compose.yml exec backend python -m pytest `
  app/tests/test_phase13s_b_match_sla.py -q -s
# -> 4 passed, elapsed_ms printed above

# Combined regression + existing matching suite + new suite
docker compose -f infra/docker-compose.yml exec backend python -m pytest `
  app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py `
  app/tests/test_phase6.py app/tests/test_phase13s_b_match_sla.py -v
# -> 31 passed

# Alembic head unchanged
docker compose -f infra/docker-compose.yml exec backend python -m alembic current
# -> f1e2d3c4b5a6 (head)

# Matching scoring untouched
git diff --stat backend/app/services/matching.py
# -> (empty)
```

## Test Gate

| Check | Result |
| --- | --- |
| Deferred backend regression (18 expected) | 18 passed |
| New SLA test suite | 4 passed (forward, reverse, negative, privacy) |
| Combined w/ existing matching suite (`test_phase6.py`) | 31 passed total |
| `alembic current` | `f1e2d3c4b5a6 (head)` — unchanged |
| `git diff backend/app/services/matching.py` | empty — scoring/threshold untouched |
| Measured forward-direction ms | ~13–17ms |
| Measured reverse-direction ms | ~12ms |

## Honest limitations

- **This measures in-process request/response latency, not a production
  queue or notification pipeline.** There is no async worker, no message
  queue, and no push notification in this codebase for matches — the
  "instant" result here is *because* the work is synchronous Python inside
  one HTTP request, run against a local Postgres in a dev container on
  loopback. A production deployment with network latency, connection pool
  contention, or a genuinely async matching pipeline could take longer,
  though almost certainly still comfortably inside 3 minutes for the current
  candidate-query approach (a single filtered `SELECT` plus O(candidates)
  in-Python scoring).
- **Matching is not auto-triggered by post creation** in the current code —
  see the "Correction to an assumption" section above. The SLA is proven for
  the `match-candidates/run` call, which is what actually executes the
  scoring/persistence work today. If a future phase adds auto-triggering on
  publish, this same synchronous call is what would run inside that request,
  so the timing conclusion transfers, but that wiring does not exist yet and
  was intentionally not added here (out of scope — "near-zero new runtime
  code").
- The dataset size here is tiny (a handful of posts per test, matching
  `test_phase6.py`'s style) — not the 50-post scale dataset from
  13SB-1/2. The SLA claim is about per-call latency of the scoring loop, and
  13SB-2's bench report already showed feed reads staying in single-digit ms
  at 50 posts; candidate generation's cost is one filtered query plus
  O(candidates) Python scoring, so it should scale similarly, but this was
  not separately re-benched at 50 posts as part of this phase.
- No new scheduler, WebSocket, or AI component was added or considered
  necessary, consistent with the SLA-max interpretation locked in
  `DECISION_LOG.md` DEC-0008-adjacent decisions and
  `PARALLEL_STREAMS_ROADMAP.md` §1.
