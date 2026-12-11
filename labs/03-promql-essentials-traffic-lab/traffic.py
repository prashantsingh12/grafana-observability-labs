"""Zero-dependency multi-route traffic simulator for Lab 03."""

from __future__ import annotations

import argparse
import random
import time
import urllib.error
import urllib.request

BASE_URL = "http://localhost:8000"

ROUTE_PLAN: tuple[tuple[str, str, float], ...] = (
    ("GET", "/catalog", 0.50),
    ("POST", "/cart", 0.25),
    ("POST", "/checkout", 0.20),
    ("GET", "/health", 0.05),
)


def pick_route() -> tuple[str, str]:
    """Select a weighted (method, path) pair for realistic multi-route traffic."""
    roll = random.random()
    cumulative = 0.0
    for method, path, weight in ROUTE_PLAN:
        cumulative += weight
        if roll < cumulative:
            return method, path
    return "GET", "/catalog"


def send_request(method: str, path: str) -> int:
    url = f"{BASE_URL}{path}"
    data = b"{}" if method == "POST" else None
    headers = {"Content-Type": "application/json"} if method == "POST" else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-route traffic simulator for Lab 03.")
    parser.add_argument(
        "--count",
        type=int,
        default=0,
        help="Total requests to send (0 = run continuously until Ctrl+C).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.25,
        help="Pause between requests in seconds (default: 0.25).",
    )
    args = parser.parse_args()

    sent = 0
    print(f"Sending multi-route traffic to {BASE_URL} (Ctrl+C to stop)...")
    try:
        while args.count == 0 or sent < args.count:
            method, path = pick_route()
            status = send_request(method, path)
            sent += 1
            print(f"[{sent:4d}] {method:<4} {path:<9} -> HTTP {status}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print(f"\nStopped traffic simulator after {sent} requests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
