"""Zero-dependency traffic generator for Lab 05 (Structured JSON Logs -> Alloy -> Loki)."""

from __future__ import annotations

import argparse
import random
import sys
import time
import urllib.error
import urllib.request

WEIGHTED_ROUTES = [
    ("GET", "/orders"),
    ("GET", "/orders"),
    ("GET", "/orders"),
    ("POST", "/payments"),
    ("POST", "/payments"),
    ("GET", "/error"),
    ("GET", "/health"),
]


def send_request(base_url: str, method: str, route: str) -> tuple[int, str]:
    req = urllib.request.Request(f"{base_url.rstrip('/')}{route}", method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate mixed JSON log traffic for Lab 05.")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of orders-api")
    parser.add_argument("--count", type=int, default=60, help="Requests to send (0 = run forever)")
    parser.add_argument("--delay", type=float, default=0.3, help="Seconds between requests")
    args = parser.parse_args()

    sent = 0
    try:
        while args.count == 0 or sent < args.count:
            method, route = random.choice(WEIGHTED_ROUTES)
            status, _body = send_request(args.url, method, route)
            sent += 1
            if sent % 10 == 0 or status >= 500:
                print(f"[{sent}] {method} {route} -> HTTP {status}")
            time.sleep(args.delay)
    except KeyboardInterrupt:
        print(f"\nStopped after {sent} requests.")
    except urllib.error.URLError as exc:
        print(f"Could not reach {args.url}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
