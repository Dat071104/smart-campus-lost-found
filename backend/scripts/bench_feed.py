"""Phase 13S-A/13S-B/13S-C: public feed latency bench.

Read-only measurement of the public feed endpoint (``GET /api/v1/posts``).
No auth needed, no AI dependency.

Phase 13S-B added:
- ``--sizes`` to sweep multiple page sizes in one run.
- ``--filter-category`` / ``--filter-post-type`` to add a filtered-query row.
- ``--dataset-sizes`` to sweep multiple dataset sizes. This mode is **not**
  read-only overall: between passes it shells out to
  ``scripts/scale_seed.py --reset --posts N`` to rebuild the dataset. The
  reseed step is a subprocess write; the bench itself still only issues GET
  requests to the feed. As a safety guard, the reseed path refuses to run
  unless ``--base-url`` targets localhost/127.0.0.1, so a sweep can never be
  pointed at a remote/shared database.

Phase 13S-C adds:
- ``--concurrency`` to fire N concurrent GET requests (via a stdlib
  ``ThreadPoolExecutor`` driving multiple ``httpx`` clients) and report
  per-level latency stats plus requests/sec. Serial (``concurrency=1``)
  remains the default behavior.
- ``--filter-matrix`` to sweep a small fixed matrix of filter combinations
  (post_type, category, location substring, date range) in one run, one
  aligned table row per combination.

All measurements still use only ``time.perf_counter`` and ``httpx`` — no new
bench libraries were added for concurrency (stdlib ``concurrent.futures``
covers it).

Single-point usage (unchanged, backward compatible):
    python scripts/bench_feed.py --base-url http://localhost:8000 --iterations 30 --size 10

Sweep usage:
    python scripts/bench_feed.py --sizes 10,25,50,100 --filter-category student_card
    python scripts/bench_feed.py --dataset-sizes 50,200,500 --sizes 10,25,50,100

Concurrency / filter-matrix usage:
    python scripts/bench_feed.py --concurrency 1,4,8,16
    python scripts/bench_feed.py --filter-matrix
"""
from __future__ import annotations

import argparse
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx

DEFAULT_BASE_URL = "http://localhost:8000"
DEFAULT_ITERATIONS = 30
MAX_PAGE_SIZE = 100
MAX_DATASET_SIZE = 500
MAX_CONCURRENCY = 64

LOCALHOST_HOSTS = {"localhost", "127.0.0.1", "::1"}


def percentile(data: list[float], pct: float) -> float:
    if not data:
        return 0.0
    k = (len(data) - 1) * pct
    f = int(k)
    c = min(f + 1, len(data) - 1)
    if f == c:
        return data[f]
    return data[f] + (data[c] - data[f]) * (k - f)


def _stats_from_durations(durations_ms: list[float]) -> dict:
    durations_ms = sorted(durations_ms)
    return {
        "count": len(durations_ms),
        "min_ms": min(durations_ms),
        "median_ms": statistics.median(durations_ms),
        "p95_ms": percentile(durations_ms, 0.95),
        "max_ms": max(durations_ms),
    }


def _measure(client: httpx.Client, url: str, params: dict, iterations: int) -> dict:
    durations_ms: list[float] = []
    last_total = None
    last_items = None

    for _ in range(iterations):
        start = time.perf_counter()
        response = client.get(url, params=params)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        response.raise_for_status()
        body = response.json()
        durations_ms.append(elapsed_ms)
        last_total = body.get("total")
        last_items = len(body.get("items", []))

    stats = _stats_from_durations(durations_ms)
    stats["posts_returned"] = last_items
    stats["total"] = last_total
    return stats


def _print_table(rows: list[dict], row_label_key: str, row_label_header: str) -> None:
    headers = [row_label_header, "filter", "count", "min_ms", "median_ms", "p95_ms", "max_ms", "posts_returned", "total"]
    widths = {h: len(h) for h in headers}
    str_rows = []
    for row in rows:
        str_row = {
            row_label_header: str(row[row_label_key]),
            "filter": row["filter"],
            "count": str(row["count"]),
            "min_ms": f"{row['min_ms']:.2f}",
            "median_ms": f"{row['median_ms']:.2f}",
            "p95_ms": f"{row['p95_ms']:.2f}",
            "max_ms": f"{row['max_ms']:.2f}",
            "posts_returned": str(row["posts_returned"]),
            "total": str(row["total"]),
        }
        str_rows.append(str_row)
        for h in headers:
            widths[h] = max(widths[h], len(str_row[h]))

    def fmt_row(values: dict) -> str:
        return "  ".join(values[h].ljust(widths[h]) for h in headers)

    print(fmt_row({h: h for h in headers}))
    print("  ".join("-" * widths[h] for h in headers))
    for str_row in str_rows:
        print(fmt_row(str_row))


def run_sweep(
    base_url: str,
    iterations: int,
    sizes: list[int],
    filter_category: str | None,
    filter_post_type: str | None,
) -> list[dict]:
    url = f"{base_url}/api/v1/posts"
    rows: list[dict] = []

    with httpx.Client(timeout=10.0) as client:
        for size in sizes:
            stats = _measure(client, url, {"page": 1, "size": size}, iterations)
            rows.append({"page_size": size, "filter": "none", **stats})

        if filter_category is not None or filter_post_type is not None:
            filter_params: dict = {"page": 1, "size": sizes[0]}
            filter_labels = []
            if filter_category is not None:
                filter_params["category"] = filter_category
                filter_labels.append(f"category={filter_category}")
            if filter_post_type is not None:
                filter_params["post_type"] = filter_post_type
                filter_labels.append(f"post_type={filter_post_type}")
            stats = _measure(client, url, filter_params, iterations)
            rows.append({"page_size": sizes[0], "filter": ",".join(filter_labels), **stats})

    return rows


def _assert_localhost(base_url: str) -> None:
    host = urlparse(base_url).hostname
    if host not in LOCALHOST_HOSTS:
        print(
            f"ERROR: --dataset-sizes reseeds the database via scale_seed.py and refuses to run "
            f"against a non-localhost --base-url (got host={host!r}). This guard exists so a "
            f"sweep can never truncate a remote/shared database.",
            file=sys.stderr,
        )
        sys.exit(1)


def run_dataset_sweep(
    base_url: str,
    iterations: int,
    sizes: list[int],
    dataset_sizes: list[int],
    filter_category: str | None,
    filter_post_type: str | None,
) -> None:
    _assert_localhost(base_url)

    scripts_dir = Path(__file__).resolve().parent
    scale_seed_path = scripts_dir / "scale_seed.py"

    for dataset_size in dataset_sizes:
        print(f"\n=== Reseeding dataset: --posts {dataset_size} (write step, not part of the read-only measurement) ===")
        result = subprocess.run(
            [sys.executable, str(scale_seed_path), "--reset", "--posts", str(dataset_size)],
            cwd=str(scripts_dir.parent),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(result.stdout)
            print(result.stderr, file=sys.stderr)
            print(f"ERROR: reseed at --posts {dataset_size} failed (exit {result.returncode}). Skipping this dataset size.", file=sys.stderr)
            continue
        for line in result.stdout.splitlines():
            if line.startswith("Phase 13S-A scale seed inventory") or line.startswith("users="):
                print(line)

        print(f"\n--- Page-size sweep at dataset_size={dataset_size} (read-only GETs) ---")
        rows = run_sweep(base_url, iterations, sizes, filter_category, filter_post_type)
        _print_table(rows, "page_size", "page_size")


def _worker_request(base_url: str, params: dict) -> float:
    url = f"{base_url}/api/v1/posts"
    with httpx.Client(timeout=10.0) as client:
        start = time.perf_counter()
        response = client.get(url, params=params)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        response.raise_for_status()
        response.json()
    return elapsed_ms


def run_concurrency_sweep(base_url: str, iterations: int, size: int, concurrency_levels: list[int]) -> list[dict]:
    """Fire `iterations` total requests at each concurrency level using a
    thread pool of `level` workers, and report latency + throughput.

    Each request is issued on its own short-lived httpx.Client (httpx clients
    are not guaranteed thread-safe for concurrent use of the same instance),
    so this measures wall-clock request latency under N concurrent in-flight
    requests, not connection-pooling behavior of a single shared client.
    """
    params = {"page": 1, "size": size}
    rows: list[dict] = []

    for level in concurrency_levels:
        durations_ms: list[float] = []
        wall_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=level) as executor:
            futures = [executor.submit(_worker_request, base_url, params) for _ in range(iterations)]
            for future in futures:
                durations_ms.append(future.result())
        wall_elapsed_s = time.perf_counter() - wall_start

        stats = _stats_from_durations(durations_ms)
        stats["requests_per_sec"] = stats["count"] / wall_elapsed_s if wall_elapsed_s > 0 else 0.0
        rows.append({"concurrency": level, "filter": "none", "posts_returned": size, "total": None, **stats})

    return rows


def _print_concurrency_table(rows: list[dict]) -> None:
    headers = ["concurrency", "count", "min_ms", "median_ms", "p95_ms", "max_ms", "requests_per_sec"]
    widths = {h: len(h) for h in headers}
    str_rows = []
    for row in rows:
        str_row = {
            "concurrency": str(row["concurrency"]),
            "count": str(row["count"]),
            "min_ms": f"{row['min_ms']:.2f}",
            "median_ms": f"{row['median_ms']:.2f}",
            "p95_ms": f"{row['p95_ms']:.2f}",
            "max_ms": f"{row['max_ms']:.2f}",
            "requests_per_sec": f"{row['requests_per_sec']:.2f}",
        }
        str_rows.append(str_row)
        for h in headers:
            widths[h] = max(widths[h], len(str_row[h]))

    def fmt_row(values: dict) -> str:
        return "  ".join(values[h].ljust(widths[h]) for h in headers)

    print(fmt_row({h: h for h in headers}))
    print("  ".join("-" * widths[h] for h in headers))
    for str_row in str_rows:
        print(fmt_row(str_row))


def _filter_matrix_combos() -> list[tuple[str, dict]]:
    """A small, fixed matrix of filter combinations exercised against the
    scale-seed dataset's known values (see backend/scripts/scale_seed.py):
    PostType lost/found, one PostCategory, a location substring matching one
    of the seeded FAKE DEMO locations, and a date range covering roughly half
    of the seeded event_time_start spread.
    """
    base = datetime(2026, 7, 1, 8, 0, 0, tzinfo=timezone.utc)
    midpoint = base + timedelta(hours=36)

    return [
        ("post_type=lost", {"post_type": "lost"}),
        ("post_type=found", {"post_type": "found"}),
        ("category=student_card", {"category": "student_card"}),
        ("category=wallet", {"category": "wallet"}),
        ("location=Library", {"location": "Library"}),
        ("keyword=FAKE DEMO", {"keyword": "FAKE DEMO"}),
        (
            f"start_date={base.date()}..end_date={midpoint.date()}",
            {"start_date": base.isoformat(), "end_date": midpoint.isoformat()},
        ),
        (
            "post_type=lost,category=student_card",
            {"post_type": "lost", "category": "student_card"},
        ),
    ]


def run_filter_matrix(base_url: str, iterations: int, size: int) -> list[dict]:
    url = f"{base_url}/api/v1/posts"
    rows: list[dict] = []

    with httpx.Client(timeout=10.0) as client:
        for label, extra_params in _filter_matrix_combos():
            params = {"page": 1, "size": size, **extra_params}
            stats = _measure(client, url, params, iterations)
            rows.append({"page_size": size, "filter": label, **stats})

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Bench the public feed endpoint latency.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Base URL of the running app (default http://localhost:8000).")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS, help="Number of requests per measurement (default 30).")
    parser.add_argument("--size", type=int, default=None, help="Single page size to request (backward-compatible single-point mode; also used as the page size for --concurrency/--filter-matrix).")
    parser.add_argument("--sizes", type=str, default=None, help="Comma-separated page sizes to sweep, e.g. 10,25,50,100 (max 100 each).")
    parser.add_argument("--dataset-sizes", type=str, default=None, help="Comma-separated dataset sizes to sweep via scale_seed.py --reset --posts N (max 500 each). Not read-only overall.")
    parser.add_argument("--filter-category", type=str, default=None, help="Add a filtered-query bench row using this category value.")
    parser.add_argument("--filter-post-type", type=str, default=None, help="Add a filtered-query bench row using this post_type value.")
    parser.add_argument("--concurrency", type=str, default=None, help="Comma-separated concurrency levels to sweep, e.g. 1,4,8,16 (max 64 each). Each level fires --iterations total requests across that many concurrent workers.")
    parser.add_argument("--filter-matrix", action="store_true", help="Sweep a small fixed matrix of post_type/category/location/date-range filter combinations.")
    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations must be at least 1")

    if args.sizes is not None:
        sizes = [int(s.strip()) for s in args.sizes.split(",") if s.strip()]
    elif args.size is not None:
        sizes = [args.size]
    else:
        sizes = [10]

    for size in sizes:
        if size < 1:
            parser.error(f"page size must be at least 1 (got {size})")
        if size > MAX_PAGE_SIZE:
            parser.error(f"page size {size} exceeds the route's cap of {MAX_PAGE_SIZE} (le=100)")

    if args.dataset_sizes is not None:
        dataset_sizes = [int(s.strip()) for s in args.dataset_sizes.split(",") if s.strip()]
        for ds in dataset_sizes:
            if ds < 1:
                parser.error(f"dataset size must be at least 1 (got {ds})")
            if ds > MAX_DATASET_SIZE:
                parser.error(f"dataset size {ds} exceeds the cap of {MAX_DATASET_SIZE}")

        run_dataset_sweep(
            args.base_url,
            args.iterations,
            sizes,
            dataset_sizes,
            args.filter_category,
            args.filter_post_type,
        )
        return

    if args.concurrency is not None:
        levels = [int(c.strip()) for c in args.concurrency.split(",") if c.strip()]
        for level in levels:
            if level < 1:
                parser.error(f"concurrency level must be at least 1 (got {level})")
            if level > MAX_CONCURRENCY:
                parser.error(f"concurrency level {level} exceeds the cap of {MAX_CONCURRENCY}")

        print("Phase 13S-C concurrency bench")
        print(f"base_url={args.base_url} iterations_per_level={args.iterations} page_size={sizes[0]} levels={levels}")
        print("NOTE: single-machine measurement, not a real load test.")
        rows = run_concurrency_sweep(args.base_url, args.iterations, sizes[0], levels)
        _print_concurrency_table(rows)
        return

    if args.filter_matrix:
        print("Phase 13S-C filter-matrix bench")
        print(f"base_url={args.base_url} iterations={args.iterations} page_size={sizes[0]}")
        rows = run_filter_matrix(args.base_url, args.iterations, sizes[0])
        _print_table(rows, "page_size", "page_size")
        return

    print("Phase 13S-B public feed bench")
    print(f"base_url={args.base_url} iterations={args.iterations} sizes={sizes}")
    rows = run_sweep(args.base_url, args.iterations, sizes, args.filter_category, args.filter_post_type)
    _print_table(rows, "page_size", "page_size")


if __name__ == "__main__":
    main()
