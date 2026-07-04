# Phase 13S-B: Bench Sweep Report

## Status

`VERIFIED`

Phase 13S-B extends the Phase 13S-A single-point feed bench
(`backend/scripts/bench_feed.py`) into a sweep tool: multiple page sizes in
one run, a filtered-query comparison row, and a self-reseeding dataset-size
sweep (50/200/500 posts), plus a host-side bench path that closes the known
13S-A gap. No new script was created; no schema/migration/API contract
change; `scale_seed.py` and `demo_seed.py` seed content were not touched.

## Scope

Included:

- `backend/scripts/bench_feed.py` extended with `--sizes`, `--filter-category`
  / `--filter-post-type`, and `--dataset-sizes`, while keeping the original
  `--size`/`--iterations`/`--base-url` flags working unchanged.
- A page-size sweep (10/25/50/100) at a fixed dataset size.
- A filtered-query bench row (`category=student_card`) alongside the
  unfiltered rows.
- A dataset-size sweep (50/200/500 posts) that reseeds via
  `scale_seed.py --reset --posts N` as a subprocess between passes, capped at
  500, and guarded to refuse running unless `--base-url` targets localhost.
- A privacy re-check at the largest dataset size (500 posts) on both the
  list and detail public endpoints.
- A host-side bench run via the backend's local `.venv` (closes 13S-A's "no
  host-side bench" limitation).
- Backend regression pytest re-run, and 12D seed restoration at the end.

Excluded:

- No new bench script — everything lives in the existing `bench_feed.py`.
- No change to `scale_seed.py`'s seed content/logic or to `demo_seed.py`.
- No new route query parameter and no migration.
- No load-testing tool, no concurrency/throughput measurement — still
  serial, single-client `time.perf_counter` measurements.

## Design Notes / Assumptions

- Confirmed via `backend/app/api/routes/posts.py` that `size` is
  `Query(default=10, ge=1, le=100)` and that the public feed supports
  `keyword`, `post_type`, `category`, `location`, `start_date`, `end_date` as
  optional filters. The sweep enforces the same `le=100` cap client-side
  (`parser.error` with a clear message) rather than silently clamping, so a
  misuse is visible immediately.
- Chose a hard cap of 500 for `--dataset-sizes`, matching the brief. Enforced
  the same way (`parser.error`), not clamped silently.
- **Dataset-size sweep is not read-only overall.** The reseed step
  (`scale_seed.py --reset --posts N`) is a real write, run as a subprocess.
  This is called out explicitly in the script's own docstring/comments and in
  the console output (`"write step, not part of the read-only measurement"`)
  so it's never confused with the actual latency measurement, which remains
  GET-only.
- **Safety guard:** before starting a dataset-size sweep, the script parses
  `--base-url` and refuses to proceed unless the hostname is
  `localhost`/`127.0.0.1`/`::1`. This exists purely so a sweep can never be
  pointed at a shared/remote database and truncate it. Verified this rejects
  a non-local URL with a clear error and exit code 1 (see Commands below).
- Reused the existing `_measure` logic (same `time.perf_counter` +
  percentile-interpolation approach as 13S-A) for every row in every sweep,
  so all numbers in this report are produced by one code path.
- The filtered-row bench uses whichever page size is first in `--sizes` (or
  `--size` in single-point mode) so the filtered vs. unfiltered comparison is
  apples-to-apples at the same page size.
- Host-side bench: confirmed `httpx` is already present in
  `backend/.venv` (0.28.1) — the same venv already used to run pytest in
  13S-A — so no new host dependency was installed. This resolves the "no
  host-side bench" limitation from 13S-A without adding new tooling.

## Real Blockers Found

None. Unlike 13S-A, no bug was found during this phase's implementation or
verification — the sweep reused the already-fixed `scale_seed.py` seed logic
unchanged, and the private-info separator convention was already correct.
The one operational hazard (a dataset-size sweep accidentally hitting a
non-local database) was addressed proactively with the localhost guard,
rather than discovered as a live incident.

## Commands Run And Results

### Preflight

| Command | Result |
| --- | --- |
| `git status --short` (before) | Clean. |
| `docker compose -f infra/docker-compose.yml ps` | `db`, `backend`, `frontend` already running/healthy. |
| `docker compose -f infra/docker-compose.yml exec backend python -m alembic current` | `f1e2d3c4b5a6 (head)` |

### Rebuild (scripts are `COPY`'d at build time, no bind mount)

| Command | Result |
| --- | --- |
| `docker compose -f infra/docker-compose.yml build backend` | Rebuilt; only the `scripts` layer changed. |
| `docker compose -f infra/docker-compose.yml up -d backend` | Recreated with the extended `bench_feed.py`. |
| `docker compose -f infra/docker-compose.yml exec backend python -m alembic current` | `f1e2d3c4b5a6 (head)` (unchanged post-rebuild). |

### Baseline Seed (50 posts)

`docker compose -f infra/docker-compose.yml exec backend python scripts/scale_seed.py --reset --posts 50`:

```
Phase 13S-A scale seed complete.
password=DemoPassword123!
Phase 13S-A scale seed inventory
users=12 posts=50 active_posts=50 fake_marked_posts=50 demo_marked_posts=50
post_type_counts={'lost': 25, 'found': 25}
```

### Page-Size Sweep + Filtered Row (50 posts, in-container)

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30 --sizes 10,25,50,100 --filter-category student_card`:

```
page_size  filter                 count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ---------------------  -----  ------  ---------  ------  ------  --------------  -----
10         none                   30     4.11    5.38       6.75    90.48   10              50
25         none                   30     4.47    5.76       7.01    7.10    25              50
50         none                   30     5.45    6.39       7.09    7.18    50              50
100        none                   30     5.36    6.61       7.88    54.54   50              50
10         category=student_card  30     4.04    4.77       6.14    7.75    8               8
```

Filtered row (`category=student_card`, `total=8`) is plausibly smaller than
the unfiltered rows (`total=50`), as expected.

### Backward Compatibility Check

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30 --size 10` (original single-point flags):

```
page_size  filter  count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ------  -----  ------  ---------  ------  ------  --------------  -----
10         none    30     4.07    4.98       6.46    14.95   10              50
```

Confirms the pre-existing `--size`/`--iterations`/`--base-url` invocation
still works unchanged.

### Dataset-Size Sweep (self-reseeding, 50/200/500)

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30 --dataset-sizes 50,200,500 --sizes 10,25,50,100`:

```
=== Reseeding dataset: --posts 50 (write step, not part of the read-only measurement) ===
Phase 13S-A scale seed inventory
users=12 posts=50 active_posts=50 fake_marked_posts=50 demo_marked_posts=50

--- Page-size sweep at dataset_size=50 (read-only GETs) ---
page_size  filter  count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ------  -----  ------  ---------  ------  ------  --------------  -----
10         none    30     4.05    4.89       6.72    10.38   10              50
25         none    30     4.65    5.68       7.35    7.78    25              50
50         none    30     5.35    6.42       6.97    7.39    50              50
100        none    30     5.44    6.38       7.70    8.32    50              50

=== Reseeding dataset: --posts 200 (write step, not part of the read-only measurement) ===
Phase 13S-A scale seed inventory
users=12 posts=200 active_posts=200 fake_marked_posts=200 demo_marked_posts=200

--- Page-size sweep at dataset_size=200 (read-only GETs) ---
page_size  filter  count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ------  -----  ------  ---------  ------  ------  --------------  -----
10         none    30     4.42    5.30       6.52    7.22    10              200
25         none    30     4.73    5.54       7.18    8.03    25              200
50         none    30     5.56    6.46       7.65    7.92    50              200
100        none    30     7.41    8.44       9.54    10.30   100             200

=== Reseeding dataset: --posts 500 (write step, not part of the read-only measurement) ===
Phase 13S-A scale seed inventory
users=12 posts=500 active_posts=500 fake_marked_posts=500 demo_marked_posts=500

--- Page-size sweep at dataset_size=500 (read-only GETs) ---
page_size  filter  count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ------  -----  ------  ---------  ------  ------  --------------  -----
10         none    30     4.46    5.46       6.55    7.97    10              500
25         none    30     5.37    6.38       8.12    8.51    25              500
50         none    30     5.69    6.43       7.31    8.13    50              500
100        none    30     7.33    9.01       10.44   11.84   100             500
```

### Safety Guard And Cap Checks

| Command | Result |
| --- | --- |
| `bench_feed.py --base-url http://evil.example.com --dataset-sizes 50 --sizes 10` | `ERROR: --dataset-sizes reseeds the database via scale_seed.py and refuses to run against a non-localhost --base-url (got host='evil.example.com')...`; exit code 1. |
| `bench_feed.py --dataset-sizes 1000 --sizes 10` | `bench_feed.py: error: dataset size 1000 exceeds the cap of 500`; argparse exit code 2. |
| `bench_feed.py --sizes 10,200` | `bench_feed.py: error: page size 200 exceeds the route's cap of 100 (le=100)`; argparse exit code 2. |

### Privacy Re-Check At 500 Posts

`GET /api/v1/posts?page=1&size=10` (list) — scripted assertion over all 10
returned items:

```
PASS: no private fields or PII markers found in 10 items. total=500
```

`GET /api/v1/posts/{id}` (detail, first item from the above) — response keys:

```
['category', 'created_at', 'description_public', 'event_time_end',
 'event_time_start', 'id', 'location_public', 'owner_user_id', 'post_type',
 'public_image_ids', 'status', 'title_public', 'updated_at']
```

No `description_private`, no `raw_form_json_private`, no `PRIVATE INFO` or
`DEMO-SCALE` substring in any public field.

### Host-Side Bench (closes 13S-A gap)

`backend/.venv/Scripts/python.exe` already has `httpx==0.28.1` installed (the
same venv used for pytest). Ran from the host, against the container's
published port:

`cd backend; ./.venv/Scripts/python.exe scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30 --sizes 10,25,50,100 --filter-category student_card`:

```
page_size  filter                 count  min_ms  median_ms  p95_ms  max_ms  posts_returned  total
---------  ---------------------  -----  ------  ---------  ------  ------  --------------  -----
10         none                   30     4.99    6.03       7.07    17.39   10              500
25         none                   30     5.80    7.26       8.76    8.90    25              500
50         none                   30     6.41    7.99       9.91    10.70   50              500
100        none                   30     8.52    9.73       10.37   60.77   100             500
10         category=student_card  30     4.88    6.32       7.21    7.46    10              72
```

This ran against the 500-post dataset state left over from the dataset-size
sweep above (hence `total=500`, `category=student_card total=72`). Host-side
numbers are directionally similar to in-container numbers but consistently a
touch higher, which is expected (an extra hop from host to the container's
published port vs. loopback inside the container).

### Backend Regression Tests

`cd backend; ./.venv/Scripts/python.exe -m pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -v`:

```
app\tests\test_phase12_admin.py .....                                    [ 27%]
app\tests\test_phase12_security_privacy.py .............                 [100%]
======================= 18 passed, 1 warning in 10.76s ========================
```

18 passed, 0 failed — matches the brief's expectation and the count observed
in 13S-A. pytest mutates the DB (same as 13S-A); restored below.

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
| `backend/scripts/bench_feed.py` | Extended (not replaced): added `--sizes`, `--filter-category`, `--filter-post-type`, `--dataset-sizes`, a localhost safety guard, page-size/dataset-size caps, and an aligned table printer. Original `--size`/`--iterations`/`--base-url` single-point mode still works. |
| `docs/reports/phase13/phase13s_b_bench_sweep_report.md` | This report. |

`.agent_ops/phase13s_b_bench_sweep/*` and `.agent_ops/IMPLEMENTATION_LOG.md`
updates are local governance artifacts and are not staged.

No changes to `backend/scripts/scale_seed.py`, `backend/scripts/demo_seed.py`,
`backend/app/api/routes/posts.py`, any schema file, or any Alembic migration.

## Audit Gate

| Check | Evidence |
| --- | --- |
| No new AI dependency | `grep -inE "vision\|ocr\|local_ai" backend/scripts/scale_seed.py backend/scripts/bench_feed.py` → no matches. |
| No schema/migration/API change | `alembic current` unchanged at `f1e2d3c4b5a6 (head)` before and after; no new route parameter added to `posts.py`; no migration file added. |
| Bench writes only via scale_seed | The dataset-size sweep's only write path is the `scale_seed.py --reset --posts N` subprocess; the bench itself issues only `GET` requests to the feed; the reseed path refuses to run against a non-localhost `--base-url` (verified: exit 1 against `evil.example.com`). |
| No private-field leak on scaled data (500) | List probe (`PASS: no private fields or PII markers found in 10 items. total=500`) and detail probe (key list has no `description_private`/`raw_form_json_private`) both clean. |
| Backward compatible | `bench_feed.py --size 10 --iterations 30` (pre-13S-B invocation) still runs and produces the same shape of output. |
| Determinism preserved | Reseeding at a given `--posts N` still uses `scale_seed.py`'s unchanged `uuid5` derivation; no changes made to that file in this phase. |
| 12D seed restored | `demo_seed.py --reset` → `users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1`. |
| Repo hygiene | `git status --short` before and after both show only `backend/scripts/bench_feed.py` and the new report modified/added; no `.agent_ops/`, `ai-agent-workspace-pack/`, or `AGENTS.md` paths appear. |

## Sweep Tables

### Page-Size Sweep (50 posts, in-container, 30 iterations each)

| page_size | filter | min_ms | median_ms | p95_ms | max_ms | posts_returned | total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | none | 4.11 | 5.38 | 6.75 | 90.48 | 10 | 50 |
| 25 | none | 4.47 | 5.76 | 7.01 | 7.10 | 25 | 50 |
| 50 | none | 5.45 | 6.39 | 7.09 | 7.18 | 50 | 50 |
| 100 | none | 5.36 | 6.61 | 7.88 | 54.54 | 50 | 50 |
| 10 | category=student_card | 4.04 | 4.77 | 6.14 | 7.75 | 8 | 8 |

### Dataset-Size Sweep (in-container, 30 iterations each)

| dataset_size | page_size | min_ms | median_ms | p95_ms | max_ms | total |
| --- | --- | --- | --- | --- | --- | --- |
| 50 | 10 | 4.05 | 4.89 | 6.72 | 10.38 | 50 |
| 50 | 25 | 4.65 | 5.68 | 7.35 | 7.78 | 50 |
| 50 | 50 | 5.35 | 6.42 | 6.97 | 7.39 | 50 |
| 50 | 100 | 5.44 | 6.38 | 7.70 | 8.32 | 50 |
| 200 | 10 | 4.42 | 5.30 | 6.52 | 7.22 | 200 |
| 200 | 25 | 4.73 | 5.54 | 7.18 | 8.03 | 200 |
| 200 | 50 | 5.56 | 6.46 | 7.65 | 7.92 | 200 |
| 200 | 100 | 7.41 | 8.44 | 9.54 | 10.30 | 200 |
| 500 | 10 | 4.46 | 5.46 | 6.55 | 7.97 | 500 |
| 500 | 25 | 5.37 | 6.38 | 8.12 | 8.51 | 500 |
| 500 | 50 | 5.69 | 6.43 | 7.31 | 8.13 | 500 |
| 500 | 100 | 7.33 | 9.01 | 10.44 | 11.84 | 500 |

Trend: median/p95 latency creeps up modestly with larger page sizes and
larger dataset sizes (e.g. `size=100` at `500` posts has the highest median
of the whole sweep at 9.01ms), consistent with more rows being
serialized/transferred per request — but all numbers stay in the single-digit
to low-double-digit millisecond range at this dataset scale, on this machine.

### Host-Side vs In-Container (500 posts, page_size=10, unfiltered)

| Environment | min_ms | median_ms | p95_ms | max_ms |
| --- | --- | --- | --- | --- |
| In-container | 4.46 | 5.46 | 6.55 | 7.97 |
| Host (via backend `.venv`, published port) | 4.99 | 6.03 | 7.07 | 17.39 |

Host-side is consistently a bit slower, which is expected given the extra
hop from host networking to the container's published port versus loopback
inside the container itself.

## Limitations

- All numbers are single-machine, single-client, serial measurements (no
  concurrency), on local Docker Desktop/WSL2. Not a production or
  network-representative benchmark, and not a load test.
- The dataset-size sweep is capped at 500 posts per the brief; larger scales
  (e.g. 5k, 50k rows) were not attempted and would need index/query-plan
  scrutiny before being meaningful.
- The filtered-query bench only exercises one filter combination
  (`category=student_card`); it does not sweep every category/post_type/date
  filter combination.
- Host-side bench max_ms shows occasional outlier spikes (e.g. 17.39ms,
  60.77ms in one in-container row) consistent with normal OS/scheduler
  jitter on a shared dev machine, not a systematic regression — reported as
  observed rather than smoothed over.
- The dataset-size sweep is not read-only overall (it reseeds via
  `scale_seed.py --reset` between passes); this is by design per the brief,
  but means running it leaves the database in the last swept dataset state
  (500 posts) until something else reseeds it — this report explicitly
  restores the 12D state afterward.
- pytest count (18 passed) matches this phase's expectation exactly; no
  discrepancy to report this time (13S-A had reported 18 against a brief
  expectation of 17).

## Self-Audit

| Question | Answer |
| --- | --- |
| Does the sweep cover multiple page sizes in one run? | Yes: 10/25/50/100 in a single invocation, aligned table output. |
| Does the sweep cover multiple dataset sizes, self-reseeding? | Yes: 50/200/500 via `scale_seed.py --reset --posts N` subprocess, each followed by a full page-size sweep. |
| Is the filtered-query bench comparable to the unfiltered rows? | Yes: same page size, same iteration count; `total` differs as expected (8 vs 50 at the 50-post baseline; 72 vs 500 at the 500-post dataset). |
| Is the reseed path guarded against pointing at a remote DB? | Yes: verified rejection with a non-localhost `--base-url` (exit 1, clear message). |
| Are the page-size and dataset-size caps enforced? | Yes: verified rejection above `le=100` and above 500, both with clear `parser.error` messages (exit code 2). |
| Was the public API re-verified clean at the largest scale (500)? | Yes: both list and detail probes clean of private fields/PII markers. |
| Is the original single-point bench invocation still valid? | Yes: `--size`/`--iterations`/`--base-url` reproduced the same output shape as before. |
| Was the 13S-A host-side bench gap closed? | Yes: ran via the existing backend `.venv` (`httpx` already present), no new host dependency installed. |
| Was the 12D fixed seed restored and confirmed? | Yes: `users=4 posts=5` after `demo_seed.py --reset`. |
| Was any AI/vision/OCR/local-AI code touched? | No. |
| Was schema/migration/API contract touched? | No. |

## Benefits

- Turns a single latency sample into a real comparison surface (page size ×
  dataset size × filter), useful for spotting a regression trend rather than
  eyeballing one number.
- The self-reseeding dataset-size sweep makes it cheap to regenerate a
  meaningfully larger dataset on demand for future demo/perf work, without
  hand-running `scale_seed.py` between every bench invocation.
- Host-side bench path removes the "container-only" caveat carried over from
  13S-A, using tooling that was already present rather than adding anything
  new.

## Costs

- The dataset-size sweep takes noticeably longer to run (three reseeds, each
  followed by a four-way page-size sweep) than the single-point bench.
- Still requires a Docker image rebuild whenever `bench_feed.py` changes,
  since there's no bind mount for `backend/scripts`.

## Risks

- The dataset-size sweep is a destructive operation by design (it truncates
  and reseeds); the localhost guard mitigates the main risk (accidentally
  targeting a shared/remote database) but does not prevent a user from
  running it against their own local dev DB and losing whatever was in it
  before — same caveat as `scale_seed.py --reset` itself already carries.
- As before, none of these numbers should be quoted as a capacity or SLA
  guarantee; they are a single local-environment sample set.

## Time Horizon

This sweep is sufficient as a slightly richer foundation for future demo/perf
work (e.g. a possible Phase 13S-C adding concurrency or a wider filter
matrix). It remains explicitly not a production capacity or load-testing
result.
