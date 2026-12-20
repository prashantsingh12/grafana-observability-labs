"""Generate normal, slow, and failing traffic for Lab 11 (Full LGTM + Exemplars)."""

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
    if index % 5 == 0:
        return True, False, "slow"
    if index % 7 == 0:
        return False, True, "error"
    return False, False, "normal"


def send_request(base_url: str, order_id: str, slow: bool, fail: bool) -> tuple[int, dict]:
    params = urllib.parse.urlencode({"slow": str(slow).lower(), "fail": str(fail).lower()})
    url = f"{base_url.rstrip('/')}/charge/{order_id}?{params}"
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


def print_sample_exemplars(base_url: str) -> None:
    metrics_url = f"{base_url.rstrip('/')}/metrics"
    req = urllib.request.Request(
        metrics_url,
        headers={"Accept": "application/openmetrics-text; version=1.0.0"},
    )
    try:
        text = urllib.request.urlopen(req, timeout=10).read().decode("utf-8")
    except Exception as exc:
        print(f"\nCould not fetch sample exemplars from {metrics_url}: {exc}")
        return

    exemplar_lines = [
        line for line in text.splitlines() if "payments_request_duration_seconds_bucket" in line and "# {" in line
    ]
    print("\nSample OpenMetrics Exemplar lines from /metrics:")
    if not exemplar_lines:
        print("  (none yet — send a few requests first)")
        return
    for line in exemplar_lines[:3]:
        print(f"  {line}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send correlated traffic through payments-api and inspect OpenMetrics exemplars."
    )
    parser.add_argument("--url", default="http://localhost:8000", help="App base URL")
    parser.add_argument("--count", type=int, default=20, help="Number of requests to send")
    parser.add_argument(
        "--mode",
        choices=["mixed", "normal", "slow", "error"],
        default="mixed",
        help="Traffic pattern",
    )
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between requests (seconds)")
    args = parser.parse_args()

    print(f"Sending {args.count} '{args.mode}' requests to {args.url} ...\n")
    for idx in range(1, args.count + 1):
        order_id = f"pay-{2000 + idx}"
        slow, fail, label = pick_flags(idx, args.mode)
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

    print_sample_exemplars(args.url)


if __name__ == "__main__":
    main()
