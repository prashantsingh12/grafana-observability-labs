"""Send normal, slow, and failing requests through Lab 09 gateway -> worker."""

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
    # Mixed pattern: mostly normal, periodic slow and error requests.
    if index % 5 == 0:
        return True, False, "slow"
    if index % 7 == 0:
        return False, True, "error"
    return False, False, "normal"


def send_request(base_url: str, order_id: str, slow: bool, fail: bool) -> tuple[int, dict]:
    params = urllib.parse.urlencode(
        {"slow": str(slow).lower(), "fail": str(fail).lower(), "region": "us-east-1"}
    )
    url = f"{base_url.rstrip('/')}/orders/{order_id}?{params}"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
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
        description="Generate traced traffic across orders-gateway and inventory-worker."
    )
    parser.add_argument("--url", default="http://localhost:8000", help="Gateway base URL")
    parser.add_argument("--count", type=int, default=15, help="Number of requests to send")
    parser.add_argument(
        "--mode",
        choices=["mixed", "normal", "slow", "error"],
        default="mixed",
        help="Traffic pattern",
    )
    parser.add_argument("--delay", type=float, default=0.4, help="Delay between requests (seconds)")
    args = parser.parse_args()

    print(f"Sending {args.count} '{args.mode}' requests to {args.url} ...\n")
    for idx in range(1, args.count + 1):
        order_id = f"ord-{1000 + idx}"
        slow, fail, label = pick_flags(idx, args.mode)
        status, payload = send_request(args.url, order_id, slow, fail)

        if status < 400:
            worker = payload.get("worker_response", {})
            gw_trace = payload.get("trace_id", "")
            wk_trace = worker.get("trace_id", "")
            traceparent = worker.get("received_traceparent", "")
            same = "MATCH" if gw_trace and gw_trace == wk_trace else "MISMATCH"
            print(
                f"[{idx:02d}] {label:6s} HTTP {status} {order_id} "
                f"trace_id={gw_trace} ({same}) traceparent={traceparent}"
            )
        else:
            detail = payload.get("detail", payload)
            trace_id = detail.get("trace_id", "") if isinstance(detail, dict) else ""
            print(f"[{idx:02d}] {label:6s} HTTP {status} {order_id} trace_id={trace_id} detail={detail}")

        if idx < args.count:
            time.sleep(args.delay)


if __name__ == "__main__":
    main()
