"""Stdlib unit tests for Bonus Lab 2 multi-channel webhook receiver."""

from __future__ import annotations

import http.client
import json
from http.server import ThreadingHTTPServer
import threading
import unittest

import app as channels_app


class ChannelsReceiverTest(unittest.TestCase):
    def setUp(self) -> None:
        with channels_app.LOCK:
            channels_app.EVENTS.clear()
            channels_app.COUNTS["slack"] = 0
            channels_app.COUNTS["discord"] = 0
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), channels_app.ChannelsHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, object]]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw)
        finally:
            conn.close()

    def test_health_and_events_schema(self) -> None:
        status, health = self._request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health, {"status": "ok", "counts": {"slack": 0, "discord": 0}})

        status, events = self._request("GET", "/events")
        self.assertEqual(status, 200)
        self.assertEqual(events["counts"], {"slack": 0, "discord": 0})
        self.assertEqual(events["events"], [])

    def test_slack_and_discord_valid_payloads(self) -> None:
        payload = json.dumps(
            {
                "status": "firing",
                "title": "[FIRING:1] HighMemoryUtilization",
                "message": "Memory high",
                "alerts": [
                    {
                        "status": "firing",
                        "labels": {
                            "alertname": "HighMemoryUtilization",
                            "host": "web-mumbai-01",
                            "location": "mumbai",
                            "team": "ops",
                            "severity": "warning",
                        },
                        "annotations": {
                            "summary": "High memory on web-mumbai-01",
                            "description": "Value 93.40%",
                        },
                    }
                ],
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}

        status, body = self._request("POST", "/slack", body=payload, headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(body["received"])
        self.assertEqual(body["counts"], {"slack": 1, "discord": 0})

        status, body = self._request("POST", "/discord", body=payload, headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(body["received"])
        self.assertEqual(body["counts"], {"slack": 1, "discord": 1})

        status, events = self._request("GET", "/events")
        self.assertEqual(status, 200)
        self.assertEqual(len(events["events"]), 2)
        self.assertEqual(events["events"][0]["channel"], "discord")
        self.assertEqual(events["events"][1]["channel"], "slack")

    def test_broken_returns_503(self) -> None:
        status, body = self._request("POST", "/broken", body=b"{}")
        self.assertEqual(status, 503)
        self.assertIn("error", body)

    def test_malformed_json_returns_400(self) -> None:
        status, body = self._request(
            "POST",
            "/slack",
            body=b"{not valid json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_oversized_content_length_returns_413(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            oversized = str(channels_app.MAX_BODY_BYTES + 1)
            conn.putrequest("POST", "/slack")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", oversized)
            conn.endheaders()
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 413)
            self.assertIn("error", json.loads(raw))
        finally:
            conn.close()

    def test_unknown_route_returns_404(self) -> None:
        status, body = self._request("POST", "/unknown", body=b"{}")
        self.assertEqual(status, 404)
        self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()
