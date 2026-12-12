"""Minimal zero-dependency HTTP workload service for Lab 04.

Provides /health, /burn/cpu, and /burn/memory endpoints so learners can
observe host and container Utilization, Saturation, and Throttling in Grafana.
"""

from __future__ import annotations

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import time
from urllib.parse import parse_qs, urlparse


def _parse_int(params: dict[str, list[str]], key: str, default: int, minimum: int, maximum: int) -> int:
    raw = params.get(key, [str(default)])[0]
    try:
        val = int(raw)
    except ValueError:
        val = default
    return max(minimum, min(maximum, val))


def burn_cpu_ms(duration_ms: int) -> dict[str, float]:
    """Run CPU-bound hashing for duration_ms milliseconds."""
    start = time.perf_counter()
    deadline = start + (duration_ms / 1000.0)
    iterations = 0
    payload = b"lab04-use-method-cpu-saturation"
    while time.perf_counter() < deadline:
        hashlib.pbkdf2_hmac("sha256", payload, b"grafana-lab04", 2000)
        iterations += 1
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return {"iterations": float(iterations), "elapsed_ms": round(elapsed_ms, 2)}


def burn_memory_mb(megabytes: int, hold_ms: int) -> dict[str, float]:
    """Allocate and touch physical memory pages briefly to raise working set."""
    start = time.perf_counter()
    size_bytes = megabytes * 1024 * 1024
    buf = bytearray(size_bytes)
    # Touch one byte per 4 KiB OS page so the kernel faults physical RAM into RSS.
    for offset in range(0, size_bytes, 4096):
        buf[offset] = 1
    time.sleep(hold_ms / 1000.0)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    del buf
    return {"allocated_mb": float(megabytes), "elapsed_ms": round(elapsed_ms, 2)}


class WorkloadHandler(BaseHTTPRequestHandler):
    """HTTP handler exposing health and synthetic CPU/memory endpoints."""

    def _send_json(self, status: int, body: dict[str, object]) -> None:
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send_json(200, {"status": "ok", "service": "lab04-workload-api"})
            return
        self._send_json(404, {"error": "not found", "hint": "Use GET /health or POST /burn/cpu or /burn/memory"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        if parsed.path == "/burn/cpu":
            duration_ms = _parse_int(params, "ms", default=200, minimum=10, maximum=2000)
            result = burn_cpu_ms(duration_ms)
            self._send_json(200, {"endpoint": "/burn/cpu", **result})
            return
        if parsed.path == "/burn/memory":
            megabytes = _parse_int(params, "mb", default=32, minimum=1, maximum=80)
            hold_ms = _parse_int(params, "hold_ms", default=500, minimum=50, maximum=3000)
            result = burn_memory_mb(megabytes, hold_ms)
            self._send_json(200, {"endpoint": "/burn/memory", **result})
            return
        self._send_json(404, {"error": "not found"})

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def main() -> int:
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), WorkloadHandler)
    print(f"lab04-workload-api listening on 0.0.0.0:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
