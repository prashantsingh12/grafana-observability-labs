#!/usr/bin/env python3
"""Trigger CPU spikes, recover hosts, or inspect webhook alerts for Bonus Lab 1."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def _request(url: str, method: str = "GET", payload: dict[str, object] | None = None) -> dict[str, object]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {} if data is None else {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Bonus Lab 1 CPU spike & recovery helper.")
    parser.add_argument(
        "--mode",
        choices=("spike", "recover", "status"),
        required=True,
        help="spike pins web-01 CPU to 92%%; recover resets both hosts; status prints health & alerts.",
    )
    parser.add_argument("--host", choices=("web-01", "db-01"), default="web-01")
    parser.add_argument("--cpu", type=float, default=92.0)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--webhook-url", default="http://127.0.0.1:5001")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    wh = args.webhook_url.rstrip("/")

    try:
        if args.mode == "spike":
            res = _request(f"{base}/simulate", method="POST", payload={"host": args.host, "cpu": args.cpu})
            print(json.dumps(res, indent=2))
            actual_cpu = float(res["cpu_percent"])
            if actual_cpu > 80.0:
                print(
                    f"\nPinned {args.host} simulated CPU gauge to {actual_cpu:.1f}%. "
                    "Wait ~40-60s and confirm FIRING via --mode status before recovering."
                )
            else:
                print(
                    f"\nPinned {args.host} simulated CPU gauge to {actual_cpu:.1f}% "
                    "(at or below the 80% alert threshold)."
                )
        elif args.mode == "recover":
            res = _request(f"{base}/reset", method="POST")
            print(json.dumps(res, indent=2))
            print("\nReset both hosts to healthy baseline. Poll --mode status until the RESOLVED webhook arrives (~50s+).")
        else:
            health = _request(f"{base}/health")
            alerts = _request(f"{wh}/alerts")
            print("=== Server Simulator Health ===")
            print(json.dumps(health, indent=2))
            print("\n=== Webhook Alerts Received ===")
            print(json.dumps(alerts, indent=2))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Error reaching or parsing lab endpoint: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
