# Phase 13S-A: Scale Seed + Feed Bench Report

## Status

`VERIFIED`

Phase 13S-A adds a deterministic, synthetic SCALE seed (12 users, 50 active
posts) and a small read-only public-feed latency bench, without touching the
Phase 12D fixed demo seed, schema, migrations, or the public API contract.

## Scope

Included:

- `backend/scripts/scale_seed.py`: parametrized (`--posts`, `--users`)
  destructive reseed to a larger synthetic dataset, plus `--list` inventory.
- `backend/scripts/bench_feed.py`: read-only latency bench against
  `GET /api/v1/posts`.
- Verification that the public feed/detail endpoints leak no private fields
  against the scaled dataset.
- Verification that reseeding is idempotent (same UUIDs/counts every run).
- Restoring the Phase 12D fixed demo state at the end of the session.

Excluded:

- No AI/vision/OCR/local-AI gateway usage.
- No schema change, no new Alembic migration, no route/schema contract edit.
- No change to `demo_seed.py`'s fixed 4-user/5-post state.

## Design Notes / Assumptions

- Reused `demo_seed.py`'s conventions directly: same `DemoPassword123!`
  password constant value, same `uuid5`-based deterministic ID derivation
  pattern (own dedicated namespace/prefix so IDs never collide with the 12D
  seed), same truncate-then-seed reset flow, and the same
  `build_public_preview` call so public text is never hand-written.
- **Private-info marker convention.** `demo_seed.py` and the sanitizer's
  `_strip_private_info_section` depend on an exact `"\n\n[PRIVATE INFO] "`
  separator between the free-text description and the private marker block.
  The first draft of `scale_seed.py` used `". [PRIVATE INFO] "` (no blank
  line) and this **did leak** the raw `[PRIVATE INFO] Fake owner marker
  DEMO-SCALE-####...` text into `description_public` on the public feed. This
  was caught by the API probe in this session (see Real Blockers Found) and
  fixed by matching the exact separator convention.
- Confirmed via `backend/app/api/routes/posts.py` that the public feed
  (`GET /api/v1/posts`) requires no auth, paginates via `page`/`size` (default
  `size=10`, max `100`), supports `post_type`, `category`, `keyword`,
  `location`, `start_date`, `end_date` filters, and orders by
  `created_at desc`. The bench targets this exact endpoint/contract.
- `location_public` and the sanitizer are dynamic (`Post.location_public` is a
  Python property that calls `sanitize_text` on read), so storing
  `location_text` with a `FAKE DEMO - ...` prefix is safe — sanitization
  happens at response time, same as the 12D seed.
- Posts are distributed round-robin across both `PostType` values and all 7
  `PostCategory` values, across 8 distinct `location_text` values, and across
  a spread of `event_time_start` timestamps (3-hour steps from a fixed base),
  so feed filters/pagination/sorting are exercisable against non-trivial data.
- Users are distributed round-robin as post owners; user `0` is seeded as
  `role=admin`, all others `role=user`, alternating `locale` EN/VI (same
  pattern as 12D).

## Real Blockers Found

### P1 fixed: private-info separator mismatch leaked PII markers into the public feed

Initial `scale_seed.py` built `description_private` as
`"... category. [PRIVATE INFO] Fake owner marker ..."` (single space, no
blank line). The sanitizer's `_strip_private_info_section` only strips
content following the exact `"\n\n[PRIVATE INFO] "` marker used by
`demo_seed.py`; anything else is left untouched by that stripping step. As a
result, the very first API probe against the scaled dataset showed raw
`[PRIVATE INFO] Fake owner marker DEMO-SCALE-0001, fake phone ...` text
inside `description_public` on `GET /api/v1/posts`.

Fix: changed the description builder to insert `"\n\n[PRIVATE INFO] "`
before the private marker block, exactly matching `demo_seed.py`. Rebuilt the
Docker image, reseeded, and re-probed — the leak is gone (see Seeded API
Probe below). No sanitizer code was changed; this was a seed-script
formatting bug, not a public-API bug.

### P2 note: no bind mount for `backend/scripts` in Docker Compose

The backend image `COPY`s `scripts/` at build time; there is no live bind
mount. Both `scale_seed.py` and `bench_feed.py` required
`docker compose build backend` + `up -d backend` before they were visible
inside the running container. This matches how `demo_seed.py` already ships
(same Dockerfile), so it is not a regression — just documented here since it
adds a build step to the verification flow.

## Commands Run And Results

### Preflight

| Command | Result |
| --- | --- |
| `git status --short` (before) | Clean. |
| `docker compose -f infra/docker-compose.yml ps` | No containers running; stack was down. |
| `docker compose -f infra/docker-compose.yml up -d` | `db` healthy, `backend` healthy, `frontend` started. |
| `docker compose -f infra/docker-compose.yml exec backend python -m alembic current` | `f1e2d3c4b5a6 (head)` |

### Scale Seed

| Command | Result |
| --- | --- |
| `docker compose -f infra/docker-compose.yml exec backend python scripts/scale_seed.py --reset --posts 50` (first attempt, buggy separator) | `users=12 posts=50 active_posts=50`; API probe found PII leak (see above). |
| `docker compose -f infra/docker-compose.yml build backend` (after fix) | Rebuilt successfully. |
| `docker compose -f infra/docker-compose.yml up -d backend` | Recreated with fixed image. |
| `docker compose -f infra/docker-compose.yml exec backend python scripts/scale_seed.py --reset --posts 50` | `users=12 posts=50 active_posts=50 fake_marked_posts=50 demo_marked_posts=50` |
| `docker compose -f infra/docker-compose.yml exec backend python scripts/scale_seed.py --list` | Same inventory, unchanged. |
| Determinism check: dump `post id=...` lines from `--list`, re-run `--reset --posts 50`, dump again, `diff` | `IDENTICAL` — all 50 post IDs and fields byte-identical across reseed. |

### Seeded API Probe (public feed + detail)

`GET /api/v1/posts?page=1&size=5` (after fix):

- `total=50`, `page=1`, `size=5`, `pages=10`.
- Response item keys: `id, owner_user_id, post_type, category, title_public,
  description_public, location_public, event_time_start, event_time_end,
  status, public_image_ids, created_at, updated_at`. **No**
  `description_private` or `raw_form_json_private` key present.
- Scripted assertion over all 5 returned items: `description_public` contains
  neither the string `PRIVATE INFO` nor any `DEMO-SCALE-####` marker →
  **PASS: no private fields or PII markers found**.
- `GET /api/v1/posts/{id}` detail probe: same key set as feed items, same
  clean result (no private fields, no PII markers).
- `GET /api/v1/posts?page=2&size=10` → returns 10 items (pagination works
  past page 1).
- `GET /api/v1/posts?post_type=lost&size=100` → `total=25` (filter works;
  matches the 25/25 lost/found split from the seed).

### Feed Bench

`docker compose -f infra/docker-compose.yml exec backend python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30`:

```
Phase 13S-A public feed bench
url=http://localhost:8000/api/v1/posts page_size=10 iterations=30
posts_returned_per_page=10 total_active_posts=50
count=30
min_ms=6.38
median_ms=8.16
p95_ms=10.45
max_ms=13.81
```

Environment: measured **inside** the `backend` container (loopback to itself
over `localhost:8000`, same container, same Docker Desktop/WSL2 host). A
host-side run was attempted but the host Python environment has no `httpx`
installed and this phase does not add host dependencies to stay minimal; the
in-container run is the one documented and is consistent with how other
Docker-based verification in this repo already runs (e.g. `demo_seed.py`
inside the container). These numbers are **not** representative of real
network latency, TLS, a reverse proxy, or concurrent load — they measure
FastAPI + Postgres query time plus loopback overhead only.

### Backend Regression Tests

`cd backend; ./.venv/Scripts/python.exe -m pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -v`:

```
app\tests\test_phase12_admin.py .....                                    [ 27%]
app\tests\test_phase12_security_privacy.py .............                 [100%]
======================= 18 passed, 1 warning in 15.16s ========================
```

Note: the task brief expected "17 passed" (citing Phase 13B); the actual,
current collection is **18 passed** (5 admin + 13 security/privacy). Reporting
the real number rather than the previously-cited one — the suite may have
gained a test since 13B. No failures.

pytest runs against the same Postgres the scale seed uses (local venv points
at `postgresql+psycopg://postgres:postgres@localhost:5432/campus_lost_found`,
the same DB Docker Compose exposes on `5432`), so it mutated the DB as
expected. Restored below.

### Restore Phase 12D State

`docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset`:

```
Phase 12D demo seed complete.
password=DemoPassword123!
Phase 12D demo seed inventory
users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1
```

Confirmed `users=4 posts=5`, matching the fixed 12D baseline required by
`frontend/e2e/09-compose-smoke.spec.ts` and 13B/13C.

## Files Changed

| File | Purpose |
| --- | --- |
| `backend/scripts/scale_seed.py` | New: parametrized deterministic synthetic scale seed (default 12 users, 50 posts). |
| `backend/scripts/bench_feed.py` | New: read-only public feed latency bench (min/median/p95/max, count, items returned). |
| `docs/reports/phase13/phase13s_a_scale_seed_bench_report.md` | This report. |

`.agent_ops/phase13s_a_scale_seed_bench/*` and
`.agent_ops/IMPLEMENTATION_LOG.md` updates are local governance artifacts and
are not staged.

## Audit Gate

| Check | Evidence |
| --- | --- |
| No new AI dependency | `grep -inE "vision\|ocr\|local_ai" backend/scripts/scale_seed.py backend/scripts/bench_feed.py` → no matches. |
| No schema/migration/API change | `alembic current` unchanged at `f1e2d3c4b5a6 (head)` before and after; no new migration file added; `posts.py` route/schema files untouched. |
| Public API leaks no private fields | Feed + detail probe item keys omit `description_private`/`raw_form_json_private`; scripted assertion confirms no `PRIVATE INFO`/`DEMO-SCALE` marker text in `description_public`. |
| Data is synthetic & marked fake | Inventory: `fake_marked_posts=50` (title has `FAKE DEMO` prefix), `demo_marked_posts=50` (`raw_form_json_private.demo=True`), out of 50 total. |
| Determinism | Reseeding twice produced an identical sorted list of `post id=...` lines (`diff` → no output, `IDENTICAL`). |
| 12D seed preserved | `demo_seed.py --reset` after this work still yields `users=4 posts=5`. |
| Repo hygiene | `git status --short` before and after both show only the two new script files; no `.agent_ops/`, `ai-agent-workspace-pack/`, or `AGENTS.md` paths appear. |

## Seed Inventory (scale seed, `--posts 50 --users 12`)

- `users=12`, `posts=50`, `active_posts=50`, `fake_marked_posts=50`,
  `demo_marked_posts=50`.
- `post_type_counts`: `lost=25`, `found=25`.
- `post_category_counts`: `electronics=7, key=7, other=7, phone=7,
  student_card=8, vehicle_related=7, wallet=7` (50 total across 7
  categories).
- 12 users: `demo-scale-user-00@example.com` (admin) through
  `demo-scale-user-11@example.com` (user), alternating `en`/`vi` locale.
- Password for all scale-seed users: `DemoPassword123!` (same constant value
  as the 12D seed, different user records/namespace).

## Bench Table

| Metric | Value (ms) |
| --- | --- |
| Iterations | 30 |
| Page size | 10 |
| min | 6.38 |
| median | 8.16 |
| p95 | 10.45 |
| max | 13.81 |

Measured in-container against the scaled dataset (50 active posts, 12
users). Labelled as environment-dependent — this is a local Docker
Desktop/WSL2 loopback number, not a production or network benchmark.

## Limitations

- Bench was only run in-container (loopback); no host-to-container or
  cross-network number was captured because the host Python environment
  lacks `httpx` and this phase intentionally avoids adding host tooling
  dependencies for a single bench run.
- Bench covers only the default/unfiltered feed query at one page size (10)
  and one dataset size (50 posts). It does not sweep page size, filters, or
  concurrent load.
- `location_public` sanitization has a known pre-existing cosmetic quirk
  (e.g. "Building B lobby" renders as "B**** B lobby" because the deterministic
  name-masking heuristic treats capitalized word sequences as possible
  names). This is inherited sanitizer behavior, not something this phase
  introduced or was asked to fix.
- Pytest count is reported as observed (18 passed) rather than the "17
  passed" figure cited in the task brief/prior phase report; not
  investigated further since it's a pass-count increase with zero failures,
  out of scope for this phase.

## Self-Audit

| Question | Answer |
| --- | --- |
| Did the scale seed produce ≥12 users and ≥50 active posts? | Yes: `users=12`, `active_posts=50`. |
| Does the bench measure the real public feed endpoint? | Yes: `GET /api/v1/posts`, no auth, min/median/p95/max/count reported. |
| Did the public API probe prove private fields are absent? | Yes, on both feed and detail responses, after the separator fix. |
| Was a real blocker found and fixed rather than hidden? | Yes: the private-info separator leak, documented above with before/after evidence. |
| Is the seed deterministic/idempotent? | Yes, verified by diffing two consecutive `--reset` runs. |
| Was the 12D fixed seed restored and confirmed? | Yes: `users=4 posts=5` after `demo_seed.py --reset`. |
| Was any AI/vision/OCR/local-AI code touched or called? | No. |
| Was schema/migration/API contract touched? | No. |

## Benefits

- Provides a reusable, parametrized dataset generator for future demo/perf
  work without risking the fixed 12D Playwright baseline.
- Establishes a first, honest (if narrow) latency baseline for the public
  feed under a moderately sized dataset.
- Caught and fixed a real private-info leak pattern in a seed script before
  it could be copied into other seed/demo tooling.

## Costs

- Adds a Docker image rebuild step to the verification flow whenever
  `backend/scripts/*.py` changes, since there's no bind mount for scripts.
- Bench script has no host-side path documented yet (container-only for now).

## Risks

- The bench result is a single local-environment sample; it should not be
  quoted as a general performance guarantee.
- Anyone copying the `[PRIVATE INFO]` convention into a new seed/demo script
  must use the exact `"\n\n[PRIVATE INFO] "` separator or risk the same leak
  found and fixed in this phase.

## Time Horizon

This proof is sufficient as a foundation for further demo/perf work (e.g. a
possible Phase 13S-B). It is not a production capacity or load-testing
result.
