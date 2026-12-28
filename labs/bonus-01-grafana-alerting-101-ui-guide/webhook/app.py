"""Hardened stdlib-only webhook receiver for Grafana Unified Alerting in Bonus Lab 1."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from urllib.parse import urlsplit

MAX_BODY_BYTES = 1_048_576  # 1 MiB safety cap
RECEIVED_ALERTS: deque[dict[str, object]] = deque(maxlen=50)
ALERTS_LOCK = threading.Lock()


class AlertHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, body: dict[str, object]) -> None:
        raw = json.dumps(body, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path.rstrip("/")
        if path == "/health":
            with ALERTS_LOCK:
                count = len(RECEIVED_ALERTS)
            self._send_json(200, {"status": "ok", "alerts_received": count})
            return
        if path == "/alerts":
            with ALERTS_LOCK:
                snapshot = list(RECEIVED_ALERTS)
            self._send_json(200, {"count": len(snapshot), "alerts": snapshot})
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path.rstrip("/")
        if path != "/alerts":
            self._send_json(404, {"error": "not found"})
            return

        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            self._send_json(400, {"error": "invalid Content-Length header"})
            return
        if length < 0:
            self._send_json(400, {"error": "negative Content-Length header"})
            return
        if length > MAX_BODY_BYTES:
            self._send_json(413, {"error": "payload too large"})
            return

        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "invalid JSON payload"})
            return

        if not isinstance(payload, dict):
            self._send_json(400, {"error": "expected JSON object"})
            return

        raw_alerts = payload.get("alerts")
        parsed_alerts: list[dict[str, object]] = []
        if isinstance(raw_alerts, list):
            for a in raw_alerts:
                if not isinstance(a, dict):
                    continue
                labels = a.get("labels") if isinstance(a.get("labels"), dict) else {}
                annotations = (
                    a.get("annotations") if isinstance(a.get("annotations"), dict) else {}
                )
                parsed_alerts.append(
                    {
                        "alertname": labels.get("alertname", ""),
                        "host": labels.get("host", ""),
                        "team": labels.get("team", ""),
                        "severity": labels.get("severity", ""),
                        "status": a.get("status", ""),
                        "summary": annotations.get("summary", ""),
                    }
                )

        record = {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "status": payload.get("status", "unknown"),
            "title": payload.get("title", ""),
            "alerts": parsed_alerts,
        }
        with ALERTS_LOCK:
            RECEIVED_ALERTS.appendleft(record)
            count = len(RECEIVED_ALERTS)
        print(f"[WEBHOOK] status={record['status']} title={record['title']}", flush=True)
        self._send_json(200, {"received": True, "count": count})

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


if __name__ == "__main__":
    print("Bonus Lab 1 alert webhook listening on 0.0.0.0:5001 (threaded)", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 5001), AlertHandler).serve_forever()
