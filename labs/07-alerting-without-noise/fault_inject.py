"""Fault-injection helper to trigger and resolve Prometheus + Loki Grafana alerts."""

from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request


def call(url: str, method: str = "GET") -> int:
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code


def main() -> int:
    parser = argparse.ArgumentParser(description="Inject or clear faults on Lab 07 orders-api.")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of orders-api")
    parser.add_argument(
        "--mode",
        choices=("normal", "outage", "recover"),
        default="outage",
        help="Traffic mode: normal, outage (fires both alerts), or recover (resolves alerts)",
    )
    parser.add_argument("--duration", type=int, default=95, help="Seconds to send traffic (outage/recover)")
    args = parser.parse_args()

    base = args.url.rstrip("/")
    try:
        if args.mode == "outage":
            call(f"{base}/fault/on", method="POST")
            print(f"Fault ENABLED. Sending failing traffic for {args.duration}s so Pending -> Firing triggers...")
        elif args.mode == "recover":
            call(f"{base}/fault/off", method="POST")
            print(f"Fault DISABLED. Sending healthy traffic for {args.duration}s so Grafana resolves alerts...")
        else:
            call(f"{base}/fault/off", method="POST")
            print("Sending 30 healthy requests...")
            for idx in range(1, 31):
                code = call(f"{base}/orders")
                if idx % 10 == 0:
                    print(f"[{idx}/30] GET /orders -> HTTP {code}")
                time.sleep(0.3)
            return 0

        deadline = time.time() + max(5, args.duration)
        count = 0
        while time.time() < deadline:
            code = call(f"{base}/orders")
            count += 1
            if count % 10 == 0:
                print(f"[{count}] GET /orders -> HTTP {code}")
            time.sleep(0.5)
        print(f"Done ({count} requests). Check http://localhost:3000/alerting/list and http://localhost:5001/alerts")
    except urllib.error.URLError as exc:
        print(f"Could not reach {base}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
