#!/usr/bin/env python3
"""Generate traffic bursts against Lab 20 AI Gateway Simulator (stdlib only)."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

TEAMS = ("support-bot", "internal-rag", "code-assistant")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send requests to Lab 20 AI Gateway.")
    parser.add_argument("--url", default="http://127.0.0.1:4000/v1/chat/completions")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument(
        "--mode",
        choices=("mixed", "normal", "fallback", "spike", "all_failed"),
        default="mixed",
    )
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be >= 1")

    succeeded = 0
    total_cost = 0.0
    for i in range(1, args.count + 1):
        team = TEAMS[(i - 1) % len(TEAMS)]
        if args.mode == "mixed":
            scenario, model, max_tokens = (
                ("normal", "gpt-4o-mini", 512),
                ("primary_429_fallback", "gpt-4o", 512),
                ("normal", "gpt-4o", 512),
                ("primary_503_fallback", "gpt-4o-mini", 512),
            )[(i - 1) % 4]
        elif args.mode == "normal":
            scenario, model, max_tokens = "normal", "gpt-4o-mini", 512
        elif args.mode == "fallback":
            scenario = "primary_429_fallback" if i % 2 == 1 else "primary_503_fallback"
            model, max_tokens = ("gpt-4o" if i % 2 == 1 else "gpt-4o-mini"), 512
        elif args.mode == "spike":
            scenario, model, max_tokens, team = "budget_spike", "gpt-4o", 4500, "code-assistant"
        else:
            scenario, model, max_tokens = "all_failed", "gpt-4o", 512

        payload = json.dumps(
            {
                "team": team,
                "model": model,
                "prompt": f"Lab 20 synthetic request #{i} ({args.mode})",
                "scenario": scenario,
                "max_tokens": max_tokens,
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
                "Verify gateway health at http://127.0.0.1:4000/health"
            )
            continue

        succeeded += 1
        cost = float(data["cost_usd"])
        total_cost += cost
        print(
            f"[{i:02d}/{args.count:02d}] team={data['team']:<14} "
            f"req={data['requested_model']:<17} served={data['served_model']:<18} "
            f"fb={str(data['fallback_used']):<5} cost=${cost:.4f}"
        )

    print(f"Summary: succeeded={succeeded}/{args.count}, total_simulated_cost=${total_cost:.4f}")
    if succeeded == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
