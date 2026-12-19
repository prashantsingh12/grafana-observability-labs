"""Generate fast, slow-scan, and N+1 SQLite traffic for Lab 10 (Tempo & TraceQL)."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request


def pick_mode(index: int, mode: str) -> str:
    if mode != "mixed":
        return mode
    if index % 5 == 0:
        return "nplus1"
    if index % 4 == 0:
        return "slow"
    return "fast"


def send_request(base_url: str, mode: str) -> tuple[int, dict]:
    params = urllib.parse.urlencode({"mode": mode})
    url = f"{base_url.rstrip('/')}/storefront?{params}"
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
        description="Send fast, slow, and N+1 requests through store-gateway -> catalog-service."
    )
    parser.add_argument("--url", default="http://localhost:8000", help="Gateway base URL")
    parser.add_argument("--count", type=int, default=15, help="Number of requests to send")
    parser.add_argument(
        "--mode",
        choices=["mixed", "fast", "slow", "nplus1"],
        default="mixed",
        help="Traffic pattern",
    )
    parser.add_argument("--delay", type=float, default=0.4, help="Delay between requests (seconds)")
    args = parser.parse_args()

    print(f"Sending {args.count} '{args.mode}' requests to {args.url} ...\n")
    for idx in range(1, args.count + 1):
        req_mode = pick_mode(idx, args.mode)
        status, payload = send_request(args.url, req_mode)

        if status < 400:
            cat = payload.get("catalog_response", {})
            gw_trace = payload.get("trace_id", "")
            cat_trace = cat.get("trace_id", "")
            queries = cat.get("query_count", "?")
            traceparent = cat.get("received_traceparent", "")
            same = "MATCH" if gw_trace and gw_trace == cat_trace else "MISMATCH"
            print(
                f"[{idx:02d}] {req_mode:6s} HTTP {status} queries={str(queries):>2s} "
                f"trace_id={gw_trace} ({same}) traceparent={traceparent}"
            )
        else:
            print(f"[{idx:02d}] {req_mode:6s} HTTP {status} detail={payload}")

        if idx < args.count:
            time.sleep(args.delay)


if __name__ == "__main__":
    main()
