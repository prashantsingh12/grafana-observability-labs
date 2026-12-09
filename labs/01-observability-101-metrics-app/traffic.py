"""Zero-dependency traffic generator for Lab 01 (/orders, /health, and /error)."""

from __future__ import annotations

import argparse
import random
import time
import urllib.error
import urllib.request

BASE_URL = "http://localhost:8000"


def send_request(path: str) -> tuple[int, str]:
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sample traffic for Lab 01.")
    parser.add_argument(
        "--count",
        type=int,
        default=40,
        help="Number of requests to send (0 = run continuously until Ctrl+C).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.4,
        help="Seconds to pause between requests (default: 0.4).",
    )
    args = parser.parse_args()

    sent = 0
    print(f"Sending sample traffic to {BASE_URL} (Ctrl+C to stop)...")
    try:
        while args.count == 0 or sent < args.count:
            roll = random.random()
            if roll < 0.75:
                path = "/orders"
            elif roll < 0.90:
                path = "/health"
            else:
                path = "/error"

            status, _body = send_request(path)
            sent += 1
            print(f"[{sent:3d}] GET {path:<8} -> HTTP {status}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped traffic generator.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
