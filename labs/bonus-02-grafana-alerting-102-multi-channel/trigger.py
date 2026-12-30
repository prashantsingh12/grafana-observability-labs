#!/usr/bin/env python3
"""Trigger memory spikes, recover to 84.19%, reset, or inspect all 3 channels for Bonus Lab 2."""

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
    parser = argparse.ArgumentParser(description="Bonus Lab 2 multi-channel alerting helper.")
    parser.add_argument(
        "--mode",
        choices=("spike", "recover", "reset", "status"),
        required=True,
        help="spike sets web-mumbai-01 memory to 93.40%%; recover sets 84.19%%; reset restores baseline; status shows all 3 channels.",
    )
    parser.add_argument("--host", choices=("web-mumbai-01", "db-london-01"), default="web-mumbai-01")
    parser.add_argument("--memory", type=float, default=None)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--channels-url", default="http://127.0.0.1:5001")
    parser.add_argument("--mailpit-url", default="http://127.0.0.1:8025")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    ch = args.channels_url.rstrip("/")
    mp = args.mailpit_url.rstrip("/")

    try:
        if args.mode == "spike":
            mem = 93.40 if args.memory is None else args.memory
            res = _request(f"{base}/simulate", method="POST", payload={"host": args.host, "memory": mem})
            print(json.dumps(res, indent=2))
            actual_mem = float(res["memory_percent"])
            if actual_mem > 85.0:
                print(
                    f"\nPinned {args.host} simulated memory gauge to {actual_mem:.2f}%. "
                    "Wait ~40-60s and run --mode status to confirm Email + Discord + Slack FIRING."
                )
            else:
                print(
                    f"\nPinned {args.host} simulated memory gauge to {actual_mem:.2f}% "
                    "(at or below the 85% alert threshold)."
                )
        elif args.mode == "recover":
            mem = 84.19 if args.memory is None else args.memory
            res = _request(f"{base}/simulate", method="POST", payload={"host": args.host, "memory": mem})
            print(json.dumps(res, indent=2))
            actual_mem = float(res["memory_percent"])
            if actual_mem <= 85.0:
                print(
                    f"\nLowered {args.host} simulated memory gauge to {actual_mem:.2f}%. "
                    "Poll --mode status until Email + Discord + Slack receive RESOLVED (~50s+)."
                )
            else:
                print(
                    f"\nWarning: {args.host} simulated memory gauge is {actual_mem:.2f}% "
                    "(still above the 85% alert threshold, so recovery will not occur)."
                )
        elif args.mode == "reset":
            res = _request(f"{base}/reset", method="POST")
            print(json.dumps(res, indent=2))
            print("\nReset both hosts to healthy baseline.")
        else:
            health = _request(f"{base}/health")
            events = _request(f"{ch}/events")
            mail = _request(f"{mp}/api/v1/messages")
            print("=== Simulator Health ===")
            print(json.dumps(health, indent=2))
            print(f"\n=== Email Inbox (Mailpit): {mail.get('total', 0)} messages ===")
            for msg in mail.get("messages", [])[:6]:
                print(f"  - {msg.get('Created', '')} | {msg.get('Subject', '')}")
            print(f"\n=== Discord & Slack Events: {events.get('counts', {})} ===")
            for ev in events.get("events", [])[:8]:
                print(
                    f"  - {ev.get('received_at', '')} | {ev.get('channel', '').upper():7s} "
                    f"| {ev.get('status', ''):8s} | {ev.get('title', '')}"
                )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Error reaching or parsing lab endpoint: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
