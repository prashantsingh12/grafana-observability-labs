"""Generate mixed normal, slow, and error traffic to test Grafana Alloy tail sampling."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request


def pick_flags(index: int, mode: str) -> tuple[bool, bool, str]:
    if mode == "normal":
        return False, False, "normal"
    if mode == "slow":
        return True, False, "slow"
    if mode == "error":
        return False, True, "error"
    # Default 30 requests: 3 slow (10,20,30), 3 error (9,18,27), 24 normal.
    if index % 10 == 0:
        return True, False, "slow"
    if index % 9 == 0:
        return False, True, "error"
    return False, False, "normal"


def send_request(base_url: str, order_id: str, slow: bool, fail: bool) -> tuple[int, dict]:
    params = urllib.parse.urlencode({"slow": str(slow).lower(), "fail": str(fail).lower()})
    url = f"{base_url.rstrip('/')}/orders/{order_id}?{params}"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return exc.code, parsed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send orders traffic through orders-api -> Grafana Alloy unified pipeline."
    )
    parser.add_argument("--url", default="http://localhost:8000", help="App base URL")
    parser.add_argument("--count", type=int, default=30, help="Number of requests to send")
    parser.add_argument(
        "--mode",
        choices=["mixed", "normal", "slow", "error"],
        default="mixed",
        help="Traffic pattern",
    )
    parser.add_argument("--delay", type=float, default=0.3, help="Delay between requests (seconds)")
    args = parser.parse_args()

    counts = {"normal": 0, "slow": 0, "error": 0}
    print(f"Sending {args.count} '{args.mode}' requests to {args.url} ...\n")
    for idx in range(1, args.count + 1):
        order_id = f"ord-{3000 + idx}"
        slow, fail, label = pick_flags(idx, args.mode)
        counts[label] += 1
        status, payload = send_request(args.url, order_id, slow, fail)

        if status < 400:
            print(
                f"[{idx:02d}] {label:6s} HTTP {status} {order_id} "
                f"latency={payload.get('latency_ms', '?')}ms trace_id={payload.get('trace_id', '')}"
            )
        else:
            detail = payload.get("detail", payload)
            trace_id = detail.get("trace_id", "") if isinstance(detail, dict) else ""
            print(
                f"[{idx:02d}] {label:6s} HTTP {status} {order_id} "
                f"trace_id={trace_id} detail={detail}"
            )

        if idx < args.count:
            time.sleep(args.delay)

    print(
        f"\nSummary sent: normal={counts['normal']}, slow={counts['slow']}, error={counts['error']} "
        f"(total={args.count})"
    )
    print("Expected in Tempo after ~6s (decision_wait=5s):")
    print(f"  - ERROR traces kept:  ~100% ({counts['error']} of {counts['error']})")
    print(f"  - Slow traces kept:   ~100% ({counts['slow']} of {counts['slow']})")
    print(f"  - Normal traces kept: ~10%  (~{round(counts['normal'] * 0.1)} of {counts['normal']})")
    print("\nInspect:")
    print("  - Alloy live component graph: http://localhost:12345")
    print("  - Grafana unified dashboard:  http://localhost:3000/d/lab12-alloy-unified")


if __name__ == "__main__":
    main()
