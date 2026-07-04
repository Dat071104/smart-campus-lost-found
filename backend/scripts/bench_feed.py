"""Phase 13S-A: public feed latency bench.

Read-only. Hits the public feed endpoint (``GET /api/v1/posts``) repeatedly
against a running app instance and reports latency stats. No auth needed,
no AI dependency, no writes.
"""
from __future__ import annotations

import argparse
import statistics
import time

import httpx

DEFAULT_BASE_URL = "http://localhost:8000"
DEFAULT_ITERATIONS = 30


def run_bench(base_url: str, iterations: int, size: int) -> None:
    url = f"{base_url}/api/v1/posts"
    params = {"page": 1, "size": size}

    durations_ms: list[float] = []
    last_total = None
    last_items = None

    with httpx.Client(timeout=10.0) as client:
        for i in range(iterations):
            start = time.perf_counter()
            response = client.get(url, params=params)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            response.raise_for_status()
            body = response.json()
            durations_ms.append(elapsed_ms)
            last_total = body.get("total")
            last_items = len(body.get("items", []))

    durations_ms.sort()
    count = len(durations_ms)

    def percentile(data: list[float], pct: float) -> float:
        if not data:
            return 0.0
        k = (len(data) - 1) * pct
        f = int(k)
        c = min(f + 1, len(data) - 1)
        if f == c:
            return data[f]
        return data[f] + (data[c] - data[f]) * (k - f)

    print("Phase 13S-A public feed bench")
    print(f"url={url} page_size={size} iterations={iterations}")
    print(f"posts_returned_per_page={last_items} total_active_posts={last_total}")
    print(f"count={count}")
    print(f"min_ms={min(durations_ms):.2f}")
    print(f"median_ms={statistics.median(durations_ms):.2f}")
    print(f"p95_ms={percentile(durations_ms, 0.95):.2f}")
    print(f"max_ms={max(durations_ms):.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bench the public feed endpoint latency.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Base URL of the running app (default http://localhost:8000).")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS, help="Number of requests to send (default 30).")
    parser.add_argument("--size", type=int, default=10, help="Page size to request (default 10, matches feed default).")
    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations must be at least 1")

    run_bench(args.base_url, args.iterations, args.size)


if __name__ == "__main__":
    main()
