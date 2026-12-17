"""Traffic and spike simulator for Lab 08 (Metrics-to-Logs Correlation)."""

from __future__ import annotations

import argparse
import random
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
    parser = argparse.ArgumentParser(description="Drive healthy or spike traffic on Lab 08 checkout-api.")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of checkout-api")
    parser.add_argument(
        "--mode",
        choices=("normal", "spike", "recover"),
        default="spike",
        help="Traffic mode: normal, spike (triggers 5xx + DB_DEADLOCK logs), or recover",
    )
    parser.add_argument("--duration", type=int, default=120, help="Seconds to run traffic")
    args = parser.parse_args()

    base = args.url.rstrip("/")
    try:
        if args.mode == "spike":
            call(f"{base}/spike/on", method="POST")
            print(f"Spike mode ENABLED for {args.duration}s. Watch Panel 1 (5xx %) and pivot to Loki!")
        else:
            call(f"{base}/spike/off", method="POST")
            print(f"Normal/recover traffic for {args.duration}s...")

        deadline = time.time() + max(5, args.duration)
        count = 0
        while time.time() < deadline:
            route = random.choice(["/catalog", "/catalog", "/checkout", "/checkout", "/health"])
            method = "POST" if route == "/checkout" else "GET"
            status = call(f"{base}{route}", method=method)
            count += 1
            if count % 15 == 0 or status >= 500:
                print(f"[{count}] {method} {route} -> HTTP {status}")
            time.sleep(0.4)
        print(f"Done ({count} requests). Open http://localhost:3000/d/metrics-logs-correlation-lab08")
    except urllib.error.URLError as exc:
        print(f"Could not reach {base}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
