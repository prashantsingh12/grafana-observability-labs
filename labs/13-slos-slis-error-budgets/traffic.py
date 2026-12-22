"""Synthetic traffic & error-budget burn injector for Lab 13 (99.9% SLO)."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request


def set_fault_rate(base_url: str, error_rate: float) -> None:
    params = urllib.parse.urlencode({"error_rate": error_rate})
    url = f"{base_url.rstrip('/')}/fault?{params}"
    req = urllib.request.Request(url, data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print(f"Configured checkout-api error_rate={data['error_rate']:.4f} "
              f"(implied burn rate={data['error_rate'] / 0.001:.1f}x vs 99.9% SLO)\n")


def send_checkout(base_url: str) -> int:
    url = f"{base_url.rstrip('/')}/checkout"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Drive healthy, burn, or recovery traffic for Lab 13."
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="checkout-api base URL")
    parser.add_argument(
        "--mode",
        choices=["healthy", "burn", "recover"],
        default="healthy",
        help="Traffic mode (healthy=0%% errors, burn=inject error_rate, recover=reset to 0%%)",
    )
    parser.add_argument(
        "--error-rate",
        type=float,
        default=0.05,
        help="Error fraction for --mode burn (0.05 = 5%% = 50x burn rate vs 99.9%% SLO)",
    )
    parser.add_argument("--duration", type=int, default=180, help="Run duration in seconds")
    parser.add_argument("--rps", type=float, default=5.0, help="Target requests per second")
    args = parser.parse_args()

    target_error_rate = args.error_rate if args.mode == "burn" else 0.0
    set_fault_rate(args.url, target_error_rate)

    interval = 1.0 / max(args.rps, 0.5)
    deadline = time.monotonic() + args.duration
    total = 0
    errors = 0
    next_report = time.monotonic() + 10.0

    print(f"Running mode='{args.mode}' for {args.duration}s at ~{args.rps:.1f} RPS ...")
    while time.monotonic() < deadline:
        status = send_checkout(args.url)
        total += 1
        if status >= 500:
            errors += 1

        now = time.monotonic()
        if now >= next_report:
            ratio = errors / max(total, 1)
            burn = ratio / 0.001
            print(f"  sent={total:4d} errors={errors:3d} ({ratio * 100:5.2f}%) implied_burn={burn:5.1f}x")
            next_report = now + 10.0

        time.sleep(interval)

    ratio = errors / max(total, 1)
    burn = ratio / 0.001
    print(f"\nDone: sent={total}, errors={errors} ({ratio * 100:.2f}%), implied_burn={burn:.1f}x")
    print("Check Grafana: http://127.0.0.1:3000/d/lab13-slo-error-budget")
    print("Check Alerts:  http://127.0.0.1:3000/alerting/list")


if __name__ == "__main__":
    main()
