"""Zero-dependency local Grafana alert webhook receiver for Lab 07."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

RECENT_ALERTS: deque[dict] = deque(maxlen=50)


class WebhookHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return

    def _send_json(self, code: int, payload: object) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        if self.path.startswith("/alerts"):
            self._send_json(200, {"count": len(RECENT_ALERTS), "events": list(RECENT_ALERTS)})
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/alerts":
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}

        ts = datetime.now(timezone.utc).strftime("%H:%M:%SZ")
        status = str(payload.get("status", "unknown")).upper()
        group_labels = payload.get("groupLabels", {})
        alerts = payload.get("alerts", [])
        titles = [a.get("labels", {}).get("alertname", "alert") for a in alerts] if isinstance(alerts, list) else []

        print(
            f"[{ts}] GRAFANA WEBHOOK status={status} group={group_labels} alerts={titles} ({len(alerts)} item(s))",
            flush=True,
        )
        RECENT_ALERTS.appendleft({"received_at": ts, "payload": payload})
        self._send_json(200, {"received": True, "count": len(RECENT_ALERTS)})


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", 5001), WebhookHandler)
    print("Local webhook receiver listening on http://0.0.0.0:5001/alerts", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
