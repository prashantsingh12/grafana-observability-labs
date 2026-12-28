"""Minimal stdlib-only webhook receiver for Grafana Unified Alerting in Lab 20."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json

RECEIVED_ALERTS: deque[dict[str, object]] = deque(maxlen=50)


class AlertHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, body: dict[str, object]) -> None:
        raw = json.dumps(body, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "alerts_received": len(RECEIVED_ALERTS)})
            return
        if self.path == "/alerts":
            self._send_json(
                200,
                {"count": len(RECEIVED_ALERTS), "alerts": list(RECEIVED_ALERTS)},
            )
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/alerts":
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            payload = {"raw": raw.decode("utf-8", errors="replace")}

        record = {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "status": payload.get("status", "unknown"),
            "title": payload.get("title", ""),
            "alerts": [
                {
                    "alertname": a.get("labels", {}).get("alertname", ""),
                    "severity": a.get("labels", {}).get("severity", ""),
                    "status": a.get("status", ""),
                    "summary": a.get("annotations", {}).get("summary", ""),
                }
                for a in payload.get("alerts", [])
            ],
        }
        RECEIVED_ALERTS.appendleft(record)
        print(f"[WEBHOOK] status={record['status']} title={record['title']}", flush=True)
        self._send_json(200, {"received": True, "count": len(RECEIVED_ALERTS)})

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


if __name__ == "__main__":
    print("Lab 20 alert webhook listening on 0.0.0.0:5001", flush=True)
    HTTPServer(("0.0.0.0", 5001), AlertHandler).serve_forever()
