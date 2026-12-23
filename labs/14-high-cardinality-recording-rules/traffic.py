"""Generate high-cardinality vs clean traffic and inspect Prometheus TSDB stats."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import time
import urllib.error
import urllib.parse
import urllib.request


def prom_instant(prom_url: str, expr: str) -> list[dict]:
    params = urllib.parse.urlencode({"query": expr})
    url = f"{prom_url.rstrip('/')}/api/v1/query?{params}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("data", {}).get("result", [])
    except Exception as exc:
        print(f"  [warn] Prometheus query failed ({expr}): {exc}")
        return []


def print_tsdb_report(prom_url: str, label: str) -> None:
    print(f"\n--- Prometheus TSDB Report ({label}) ---")
    head = prom_instant(prom_url, "prometheus_tsdb_head_series")
    mem = prom_instant(prom_url, 'process_resident_memory_bytes{job="prometheus"}')
    top = prom_instant(prom_url, 'topk(5, count by (__name__) ({__name__=~"api_.*"}))')

    head_val = head[0]["value"][1] if head else "n/a"
    mem_mb = f"{float(mem[0]['value'][1]) / (1024 * 1024):.1f} MB" if mem else "n/a"
    print(f"  Active head series: {head_val}")
    print(f"  Prometheus RAM:     {mem_mb}")
    if top:
        print("  Top api_* series by metric name:")
        for row in top:
            name = row["metric"].get("__name__", "unknown")
            count = row["value"][1]
            print(f"    - {name}: {count} series")
    else:
        print("  Top api_* series: (no data yet — wait for one 15s scrape)")


def set_bad_metrics(base_url: str, enabled: bool) -> None:
    url = f"{base_url.rstrip('/')}/cardinality?enabled={str(enabled).lower()}"
    req = urllib.request.Request(url, data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        info = json.loads(resp.read().decode("utf-8"))
        print(
            f"Set bad_metrics_enabled={info['bad_metrics_enabled']} "
            f"(created={info['bad_series_created']}/{info['max_bad_series_cap']})"
        )


def hit_orders(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code


def send_burst(base_url: str, count: int) -> None:
    target = f"{base_url.rstrip('/')}/orders"
    print(f"Sending {count} concurrent requests to {target} ...")
    ok = 0
    err = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        for status in pool.map(hit_orders, [target] * count):
            if status >= 500:
                err += 1
            else:
                ok += 1
    print(f"Done: {ok} OK, {err} 5xx")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Trigger high-cardinality series and check Prometheus TSDB memory."
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="cardinality-api URL")
    parser.add_argument("--prom-url", default="http://127.0.0.1:9090", help="Prometheus URL")
    parser.add_argument(
        "--mode",
        choices=["explode", "clean", "check"],
        default="explode",
        help="explode=enable bad labels + burst, clean=disable bad labels + burst, check=query TSDB only",
    )
    parser.add_argument("--count", type=int, default=800, help="Requests to send")
    args = parser.parse_args()

    if args.mode == "check":
        print_tsdb_report(args.prom_url, "check")
        return

    print_tsdb_report(args.prom_url, "before")
    set_bad_metrics(args.url, enabled=(args.mode == "explode"))
    send_burst(args.url, args.count)
    print("\nWaiting 16s for next 15s Prometheus scrape ...")
    time.sleep(16)
    print_tsdb_report(args.prom_url, "after")
    print("\nInspect:")
    print("  - Grafana Dashboard: http://127.0.0.1:3000/d/lab14-cardinality-rules")
    print("  - TSDB Status Page:  http://127.0.0.1:9090/tsdb-status")
    print("  - Recording Rules:   http://127.0.0.1:9090/rules")


if __name__ == "__main__":
    main()
