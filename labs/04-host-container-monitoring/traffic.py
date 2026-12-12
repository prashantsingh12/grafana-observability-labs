"""Zero-dependency workload simulator for Lab 04 (CPU & Memory saturation)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import random
import time
import urllib.error
import urllib.request

BASE_URL = "http://localhost:8000"


def send_request(method: str, path: str) -> int:
    url = f"{BASE_URL}{path}"
    data = b"{}" if method == "POST" else None
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code


def pick_action(mode: str) -> tuple[str, str]:
    if mode == "cpu":
        return ("POST", "/burn/cpu?ms=300")
    if mode == "memory":
        return ("POST", "/burn/memory?mb=48&hold_ms=800")
    roll = random.random()
    if roll < 0.60:
        return ("POST", "/burn/cpu?ms=250")
    if roll < 0.90:
        return ("POST", "/burn/memory?mb=36&hold_ms=600")
    return ("GET", "/health")


def main() -> int:
    parser = argparse.ArgumentParser(description="Container CPU & memory traffic simulator for Lab 04.")
    parser.add_argument(
        "--mode",
        choices=("mixed", "cpu", "memory"),
        default="mixed",
        help="Workload profile to generate (default: mixed).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=3,
        help="Concurrent worker threads to trigger CPU throttling (default: 3).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=0,
        help="Total requests to send (0 = run continuously until Ctrl+C).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.20,
        help="Pause between batches in seconds (default: 0.20).",
    )
    args = parser.parse_args()

    sent = 0
    print(f"Sending {args.mode} workload ({args.workers} workers) to {BASE_URL} (Ctrl+C to stop)...")
    try:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            while args.count == 0 or sent < args.count:
                batch_size = max(1, args.workers)
                if args.count > 0:
                    batch_size = min(batch_size, args.count - sent)
                actions = [pick_action(args.mode) for _ in range(batch_size)]
                futures = [pool.submit(send_request, method, path) for method, path in actions]
                for (method, path), fut in zip(actions, futures):
                    status = fut.result()
                    sent += 1
                    print(f"[{sent:4d}] {method:<4} {path:<30} -> HTTP {status}")
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print(f"\nStopped traffic simulator after {sent} requests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
