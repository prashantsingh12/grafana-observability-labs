"""Zero-dependency traffic generator for Lab 02 (/orders, /slow, /health, and /error)."""

from __future__ import annotations

import argparse
import random
import time
import urllib.error
import urllib.request

BASE_URL = "http://localhost:8000"


def send_request(path: str) -> int:
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate mixed traffic for Lab 02.")
    parser.add_argument(
        "--count",
        type=int,
        default=60,
        help="Total requests to send (0 = run continuously until Ctrl+C).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.35,
        help="Pause between requests in seconds (default: 0.35).",
    )
    args = parser.parse_args()

    sent = 0
    print(f"Sending mixed traffic to {BASE_URL} (Ctrl+C to stop)...")
    try:
        while args.count == 0 or sent < args.count:
            roll = random.random()
            if roll < 0.65:
                path = "/orders"
            elif roll < 0.82:
                path = "/slow"
            elif roll < 0.92:
                path = "/health"
            else:
                path = "/error"

            status = send_request(path)
            sent += 1
            print(f"[{sent:3d}] GET {path:<8} -> HTTP {status}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped traffic generator.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
