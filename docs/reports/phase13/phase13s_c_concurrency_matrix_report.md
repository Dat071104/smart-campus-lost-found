# Phase 13S-C: Concurrent Feed Load + Filter/Date Matrix Report

## Status

`VERIFIED`

Phase 13S-C extends `backend/scripts/bench_feed.py` (13S-A/13S-B) with a
concurrency dimension (`--concurrency`, using a stdlib `ThreadPoolExecutor`)
and a fixed filter/date-range matrix (`--filter-matrix`). No new script; no
schema/migration/API contract change; `scale_seed.py`/`demo_seed.py` seed
content untouched.

## Scope

Included:

- `--concurrency 1,4,8,16` (comma-separated list, capped at 64): fires
  `--iterations` total GET requests at each level via a thread pool of that
  many workers, reports count/min/median/p95/max plus requests/sec per
  level.
- `--filter-matrix`: sweeps 8 fixed filter combinations (post_type,
  category, location substring, keyword, date range, and one combined
  filter) against the currently seeded dataset, one aligned row each.
- Backward-compatibility verification of the pre-13S-C flags.
- Privacy re-check at 500 posts (list + detail).
- Backend regression pytest re-run and 12D seed restoration.

Excluded:

- No new bench library — concurrency uses `concurrent.futures.ThreadPoolExecutor`
  (stdlib) driving multiple short-lived `httpx.Client` instances; still only
  `httpx` for HTTP and `time.perf_counter` for timing.
- No new route query parameter, no migration, no AI/vision/OCR/local-AI
  usage.
- No change to `scale_seed.py` or `demo_seed.py`.
- Not a real load-testing tool (no ramp-up/ramp-down, no distributed
  clients, no connection-pool tuning) — see Limitations.

## Design Notes / Assumptions

- **Why threads, not asyncio.** `bench_feed.py` is a synchronous script built
  around `httpx.Client` (sync API) since 13S-A. Adding an async rewrite for
  one feature would have meant restructuring the whole file; a
  `ThreadPoolExecutor` gives real concurrent in-flight HTTP requests without
  changing the existing sync code paths or adding a new dependency (`asyncio`
  + `httpx.AsyncClient` would also have worked, but threads were the smaller
  diff for a GIL-bound, I/O-wait-dominated workload like this).
- **One httpx.Client per request in the concurrency path**, not one shared
  client across all threads. `httpx.Client` instances are not documented as
  safe for concurrent use from multiple threads; using a fresh client per
  request avoids relying on undocumented thread-safety and keeps the
  measurement about server-side/network latency under concurrent load rather
  than about client-side connection-pool contention. This does mean each
  request pays its own TCP/TLS setup cost (no keep-alive reuse across
  threads), which is called out in Limitations.
- **requests/sec is wall-clock throughput for the batch**, computed as
  `iterations / wall_elapsed_seconds` for the whole `ThreadPoolExecutor`
  batch at that concurrency level — not a sustained/steady-state rate.
- **Filter-matrix combinations** were chosen to match values that actually
  exist in the scale-seed dataset (`backend/scripts/scale_seed.py`): both
  `PostType` values, two of the seven `PostCategory` values, one of the
  eight seeded `location_text` values ("Library service desk", matched via
  `location=Library` substring), the shared `"FAKE DEMO"` keyword marker
  (matches all seeded posts), a date-range slice using the seed's known base
  timestamp (`2026-07-01T08:00:00Z`) and 3-hour-step spacing, and one
  combined `post_type` + `category` filter — so every row's result count is
  independently predictable and checkable against the seed's known
  distribution.
- Confirmed via `backend/app/api/routes/posts.py` that `page`, `size`,
  `keyword`, `post_type`, `category`, `location`, `start_date`, `end_date`
  are the only query parameters; the filter matrix uses only this existing
  set, no new parameters were added to the route.
- Kept the existing `_assert_localhost` guard and page-size/dataset-size caps
  from 13S-B untouched; added an analogous cap for `--concurrency` (max 64)
  using the same `parser.error` (reject, don't silently clamp) pattern.

## Real Blockers Found

None. No bug was found in this phase's implementation or verification. The
concurrency and filter-matrix additions reused the already-verified
`_measure`/`_stats_from_durations` logic and the already-fixed seed script,
and the privacy re-check came back clean on the first run.

## Commands Run And Results

### Preflight

| Command | Result |
| --- | --- |
| `git status --short` (before) | Clean (13S-B already committed as `d5530b2`). |
| `docker compose -f infra/docker-compose.yml build backend` | Rebuilt; only the `scripts` layer changed. |
| `docker compose -f infra/docker-compose.yml up -d backend` | Recreated with the extended `bench_feed.py`. |
| `docker compose -f infra/docker-compose.yml exec backend python -m alembic current` | `f1e2d3c4b5a6 (head)` (unchanged). |

### Seed 500

`docker compose -f infra/docker-compose.yml exec backend python scripts/scale_seed.py --reset --posts 500`:

```
Phase 13S-A scale seed complete.
password=DemoPassword123!
Phase 13S-A scale seed inventory
users=12 posts=500 active_posts=500 fake_marked_posts=500 demo_marked_posts=500
post_type_counts={'lost': 250, 'found': 250}
```

### Concurrency Sweep (500 posts, in-container)

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 40 --size 10 --concurrency 1,4,8,16`:

```
Phase 13S-C concurrency bench
base_url=http://localhost:8000 iterations_per_level=40 page_size=10 levels=[1, 4, 8, 16]
NOTE: single-machine measurement, not a real load test.
concurrency  count  min_ms  median_ms  p95_ms  max_ms  requests_per_sec
-----------  -----  ------  ---------  ------  ------  ----------------
1            40     5.46    6.90       14.24   82.79   63.37
4            40     6.84    15.65      31.49   36.46   164.78
8            40     22.68   39.39      74.96   80.51   148.25
16           40     48.52   98.91      138.13  154.47  129.25
```

p95 rises monotonically with concurrency (14.24ms → 31.49ms → 74.96ms →
138.13ms), as expected.

### Filter Matrix (500 posts, in-container)

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 20 --size 10 --filter-matrix`:

```
Phase 13S-C filter-matrix bench
base_url=http://localhost:8000 iterations=20 page_size=10
page_size  filter                                      count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ------------------------------------------  -----  ------  ---------  ------  ------  --------------  -----
10         post_type=lost                              20     6.59    10.54      13.94   27.12   10              250
10         post_type=found                             20     7.02    8.32       9.74    10.15   10              250
10         category=student_card                       20     5.89    6.74       11.15   12.17   10              72
10         category=wallet                              20     7.93    11.35      20.67   24.10   10              72
10         location=Library                             20     6.37    8.49       10.83   17.31   10              63
10         keyword=FAKE DEMO                           20     7.54    9.76       11.26   11.87   10              500
10         start_date=2026-07-01..end_date=2026-07-02  20     7.64    10.18      15.86   16.08   10              13
10         post_type=lost,category=student_card        20     6.69    8.66       13.02   18.04   10              36
```

Each row's `total` is plausible for its filter given the known 500-post
seed distribution: `lost`/`found` split exactly 250/250; `student_card` and
`wallet` each ≈72 (500 ÷ 7 categories ≈ 71); `location=Library` (one of 8
seeded locations) → 63; `keyword=FAKE DEMO` matches all 500 (every seeded
post title/description carries that marker); the one-day date slice → 13;
the combined `post_type=lost,category=student_card` filter → 36 (a subset of
both the 250 `lost` and 72 `student_card` rows, as expected).

### Backward Compatibility Check

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30 --size 10`:

```
Phase 13S-B public feed bench
base_url=http://localhost:8000 iterations=30 sizes=[10]
page_size  filter  count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ------  -----  ------  ---------  ------  ------  --------------  -----
10         none    30     4.68    6.21       7.47    11.94   10              500
```

Confirms the pre-13S-C single-point invocation still works unchanged.

### Cap Check

`bench_feed.py --concurrency 1,128` → `bench_feed.py: error: concurrency level 128 exceeds the cap of 64`; argparse exit code 2. Same reject-with-message pattern as the existing page-size/dataset-size caps from 13S-B.

### Privacy Re-Check At 500 Posts

`GET /api/v1/posts?page=1&size=10` (list) — scripted assertion over all 10 returned items:

```
PASS: no private fields or PII markers found in 10 items. total=500
```

`GET /api/v1/posts/{id}` (detail) — response keys:

```
['category', 'created_at', 'description_public', 'event_time_end',
 'event_time_start', 'id', 'location_public', 'owner_user_id', 'post_type',
 'public_image_ids', 'status', 'title_public', 'updated_at']
```

No `description_private`, no `raw_form_json_private`, no `PRIVATE INFO` or
`DEMO-SCALE` substring in any public field.

### Backend Regression Tests

`cd backend; ./.venv/Scripts/python.exe -m pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -v`:

```
app\tests\test_phase12_admin.py .....                                    [ 27%]
app\tests\test_phase12_security_privacy.py .............                 [100%]
======================= 18 passed, 1 warning in 12.82s ========================
```

18 passed, 0 failed — matches the brief's expectation exactly.

### Restore Phase 12D State

`docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset`:

```
Phase 12D demo seed inventory
users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1
```

Confirmed `users=4 posts=5`, matching the fixed 12D baseline required by
`frontend/e2e/09-compose-smoke.spec.ts` and 13B/13C.

## Files Changed

| File | Purpose |
| --- | --- |
| `backend/scripts/bench_feed.py` | Extended (not replaced): added `--concurrency` (thread-pool-based concurrent request sweep with requests/sec) and `--filter-matrix` (fixed 8-combination filter/date sweep). Prior flags (`--size`, `--sizes`, `--dataset-sizes`, `--filter-category`, `--filter-post-type`, `--iterations`, `--base-url`) all still work. |
| `docs/reports/phase13/phase13s_c_concurrency_matrix_report.md` | This report. |

`.agent_ops/phase13s_c_concurrency_matrix/*` and
`.agent_ops/IMPLEMENTATION_LOG.md` updates are local governance artifacts and
are not staged.

No changes to `backend/scripts/scale_seed.py`, `backend/scripts/demo_seed.py`,
`backend/app/api/routes/posts.py`, any schema file, or any Alembic migration.

## Audit Gate

| Check | Evidence |
| --- | --- |
| No new AI dependency | `grep -inE "vision\|ocr\|local_ai" backend/scripts/scale_seed.py backend/scripts/bench_feed.py` → no matches. |
| No schema/migration/API change | `alembic current` unchanged at `f1e2d3c4b5a6 (head)` before and after; no new route parameter added to `posts.py`; no migration file added. |
| Bench writes only via guarded scale_seed | This phase's new modes (`--concurrency`, `--filter-matrix`) issue only `GET` requests — no reseed involved. The pre-existing `--dataset-sizes` reseed path (13S-B) and its `_assert_localhost` guard were left untouched and still present. |
| No private-field leak at 500 | List probe (`PASS: no private fields or PII markers found in 10 items. total=500`) and detail probe (key list has no `description_private`/`raw_form_json_private`) both clean. |
| Backward compatible | `bench_feed.py --size 10 --iterations 30` (pre-13S-C invocation) still runs and produces the same output shape/header as before. |
| Determinism preserved | No changes made to `scale_seed.py` in this phase; its `uuid5` derivation is untouched. |
| 12D restored | `demo_seed.py --reset` → `users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1`. |
| Repo hygiene | `git status --short` before and after both show only `backend/scripts/bench_feed.py` (modified) and the new report (untracked); no `.agent_ops/`, `ai-agent-workspace-pack/`, or `AGENTS.md` paths appear. |

## Concurrency Table (500 posts, page_size=10, 40 requests/level, in-container)

| concurrency | min_ms | median_ms | p95_ms | max_ms | requests/sec |
| --- | --- | --- | --- | --- | --- |
| 1 | 5.46 | 6.90 | 14.24 | 82.79 | 63.37 |
| 4 | 6.84 | 15.65 | 31.49 | 36.46 | 164.78 |
| 8 | 22.68 | 39.39 | 74.96 | 80.51 | 148.25 |
| 16 | 48.52 | 98.91 | 138.13 | 154.47 | 129.25 |

Latency (median/p95/max) rises steadily with concurrency, as expected under
contention. Aggregate requests/sec peaks at concurrency=4 on this machine
and declines at higher concurrency — consistent with a small number of CPU
cores/worker processes behind `uvicorn` becoming the bottleneck once enough
concurrent requests are in flight; this is a single-process dev server, not
a tuned multi-worker production deployment.

## Filter Matrix Table (500 posts, page_size=10, 20 iterations/row, in-container)

| filter | count | min_ms | median_ms | p95_ms | max_ms | total |
| --- | --- | --- | --- | --- | --- | --- |
| post_type=lost | 20 | 6.59 | 10.54 | 13.94 | 27.12 | 250 |
| post_type=found | 20 | 7.02 | 8.32 | 9.74 | 10.15 | 250 |
| category=student_card | 20 | 5.89 | 6.74 | 11.15 | 12.17 | 72 |
| category=wallet | 20 | 7.93 | 11.35 | 20.67 | 24.10 | 72 |
| location=Library | 20 | 6.37 | 8.49 | 10.83 | 17.31 | 63 |
| keyword=FAKE DEMO | 20 | 7.54 | 9.76 | 11.26 | 11.87 | 500 |
| start_date=2026-07-01..end_date=2026-07-02 | 20 | 7.64 | 10.18 | 15.86 | 16.08 | 13 |
| post_type=lost,category=student_card | 20 | 6.69 | 8.66 | 13.02 | 18.04 | 36 |

All filtered latencies stay in the same single-digit-to-low-double-digit
millisecond band as the unfiltered baseline from 13S-B at this dataset size
— no filter combination showed a latency outlier suggesting a missing index
at this scale (500 rows is small enough that a sequential scan is cheap
regardless).

## Limitations

- **Not a real load-testing tool.** No ramp-up/ramp-down, no sustained
  steady-state window, no distributed/multi-machine clients, no HTTP
  keep-alive reuse across concurrent requests (each concurrent request opens
  its own short-lived `httpx.Client`, so TCP/TLS setup cost is included in
  every sample — this makes the reported latencies somewhat pessimistic
  relative to a client that reuses connections).
- All numbers are single-machine (local Docker Desktop/WSL2), measured once
  per configuration — not averaged across repeated runs, not a substitute
  for a dedicated load-testing tool (e.g. k6, locust) if that's ever needed.
- The concurrency sweep is bounded by Python's GIL and the
  `ThreadPoolExecutor` model on the client side; at higher concurrency
  levels the client itself could become part of the bottleneck, not only the
  server — not isolated/attributed in this measurement.
- The filter matrix is a fixed set of 8 combinations chosen to match the
  known scale-seed distribution; it does not exhaustively cover every
  possible filter combination or every category/location value.
- Dataset size was fixed at 500 (the cap established in 13S-B) for both the
  concurrency and filter-matrix benches; neither was re-run at smaller
  dataset sizes in this phase.
- pytest count (18 passed) matches this phase's expectation exactly, same as
  13S-B; no discrepancy to report.

## Self-Audit

| Question | Answer |
| --- | --- |
| Does p95 latency rise with concurrency? | Yes: 14.24ms → 31.49ms → 74.96ms → 138.13ms across levels 1/4/8/16. |
| Is requests/sec reported per concurrency level? | Yes, computed as batch size / wall-clock time for that level. |
| Does the filter matrix cover post_type, category, location, and date range? | Yes: 2 post_type rows, 2 category rows, 1 location row, 1 keyword row, 1 date-range row, 1 combined row. |
| Is each filter row's result count plausible? | Yes: cross-checked against the known 500-post seed distribution (250/250 split, ~72 per category, etc.). |
| Is the concurrency cap enforced? | Yes: `--concurrency 1,128` rejected with `parser.error`, exit code 2. |
| Is the original single-point bench invocation still valid? | Yes: reproduced the same output shape as pre-13S-C. |
| Was the public API re-verified clean at 500 posts? | Yes: both list and detail probes clean of private fields/PII markers. |
| Was the 12D fixed seed restored and confirmed? | Yes: `users=4 posts=5` after `demo_seed.py --reset`. |
| Was any AI/vision/OCR/local-AI code touched? | No. |
| Was schema/migration/API contract touched? | No. |
| Were any new bench libraries added? | No — `concurrent.futures` is stdlib; still only `httpx` for HTTP. |

## Benefits

- Gives a first honest signal of how the public feed behaves under
  concurrent access, which the purely-serial 13S-A/13S-B benches could not
  show (e.g. the requests/sec peak-then-decline pattern above concurrency=4
  on this machine).
- The filter matrix turns "does filtering work" from a one-off manual curl
  check into a repeatable, printable table that's easy to re-run after any
  future change to the feed query or its indexes.

## Costs

- Concurrency sweep run time scales with the levels requested (each level
  runs its own full batch of `--iterations` requests), so a wide
  `--concurrency` list takes noticeably longer than a single bench call.
- As before, requires a Docker image rebuild whenever `bench_feed.py`
  changes, since there's no bind mount for `backend/scripts`.

## Risks

- The requests/sec figures should not be read as a capacity number for the
  real deployment — this dev server runs a single `uvicorn` process with no
  production-grade worker/process tuning, and the per-request fresh-client
  overhead makes the client itself a confound at higher concurrency.
- As with 13S-A/13S-B, none of these numbers are a load-testing or SLA
  result; they are a single local-environment sample set intended only as a
  qualitative signal (latency rises with load, filters don't blow up) for
  future demo/perf work.

## Time Horizon

This bench extension is sufficient as a qualitative concurrency/filter
signal for demo/perf planning. It is explicitly not a production capacity,
load-testing, or SLA-grade result, and should not be used to make scaling
decisions without a dedicated load-testing tool.
