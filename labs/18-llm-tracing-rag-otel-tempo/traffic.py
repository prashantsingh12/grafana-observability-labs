#!/usr/bin/env python3
"""Generate mixed RAG/agent trace scenarios against Lab 18 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

MODES = ("normal", "slow_retrieval", "slow_tool", "tool_error")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send test requests to Lab 18 RAG agent API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000/ask")
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--mode", choices=("mixed",) + MODES, default="mixed")
    args = parser.parse_args()

    succeeded = 0
    for i in range(1, args.count + 1):
        scenario = MODES[(i - 1) % len(MODES)] if args.mode == "mixed" else args.mode
        payload = json.dumps(
            {
                "question": f"Where is my order #ORD-{4800 + i}, and what is your return policy?",
                "scenario": scenario,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            args.url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as exc:
            print(
                f"[{i:02d}/{args.count:02d}] WARNING: request failed ({exc}). "
                "Verify the API is ready at http://127.0.0.1:8000/health"
            )
            continue

        succeeded += 1
        print(
            f"[{i:02d}/{args.count:02d}] scenario={data['scenario']:<14} "
            f"attempts={data['tool_attempts']} total_ms={data['total_ms']:<6} "
            f"trace_id={data['trace_id']}"
        )

    if succeeded == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
