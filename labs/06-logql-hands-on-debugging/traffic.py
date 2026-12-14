"""Zero-dependency traffic generator for Lab 06 (LogQL Filtering & Logs-to-Metrics)."""

from __future__ import annotations

import argparse
import random
import sys
import time
import urllib.error
import urllib.request

NORMAL_ROUTES = [
    ("GET", "/orders"),
    ("GET", "/orders"),
    ("GET", "/orders"),
    ("POST", "/payments"),
    ("POST", "/payments"),
    ("POST", "/refunds"),
    ("GET", "/health"),
]

BURST_ERROR_ROUTES = [
    ("POST", "/payments?fail=true"),
    ("POST", "/payments?fail=true"),
    ("POST", "/refunds"),
    ("GET", "/orders"),
]


def send_request(base_url: str, method: str, route: str) -> int:
    req = urllib.request.Request(f"{base_url.rstrip('/')}{route}", method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as err:
        err.read()
        return err.code


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate order/payment log traffic for Lab 06.")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of orders-api")
    parser.add_argument("--count", type=int, default=80, help="Total requests to send (0 = run forever)")
    parser.add_argument("--delay", type=float, default=0.25, help="Seconds between requests")
    parser.add_argument(
        "--burst-errors",
        action="store_true",
        help="Simulate an elevated payment/refund failure spike",
    )
    args = parser.parse_args()

    routes = BURST_ERROR_ROUTES if args.burst_errors else NORMAL_ROUTES
    sent = 0
    errors = 0

    try:
        while args.count == 0 or sent < args.count:
            method, route = random.choice(routes)
            status = send_request(args.url, method, route)
            sent += 1
            if status >= 400:
                errors += 1
            if sent % 10 == 0 or status >= 500:
                print(f"[{sent}] {method} {route} -> HTTP {status} (errors={errors})")
            time.sleep(args.delay)
    except KeyboardInterrupt:
        print(f"\nStopped after {sent} requests ({errors} error responses).")
    except urllib.error.URLError as exc:
        print(f"Could not reach {args.url}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
