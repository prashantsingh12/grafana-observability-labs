#!/usr/bin/env python3
"""Unit tests for Bonus Lab 1 two-host server simulator.

Run locally or inside the container:
  python -m unittest -v test_app.py
  docker compose exec server-sim python -m unittest -v test_app.py
"""

from __future__ import annotations

import os
import unittest

os.environ["SIMULATE_BACKGROUND"] = "false"

from prometheus_client import CollectorRegistry
from pydantic import ValidationError

import app as sim_app


class TestServerSimulator(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = CollectorRegistry()
        self.m = sim_app.ServerMetrics(registry=self.registry)

    def _sample(self, name: str, host: str) -> float | None:
        return self.registry.get_sample_value(name, {"host": host, "env": sim_app.ENV})

    def test_initial_baseline_and_preinitialized_error_counters(self) -> None:
        self.assertEqual(self._sample("server_cpu_usage_percent", "web-01"), 28.0)
        self.assertEqual(self._sample("server_cpu_usage_percent", "db-01"), 34.0)
        self.assertEqual(self._sample("server_memory_usage_percent", "web-01"), 44.0)
        self.assertEqual(self._sample("server_memory_usage_percent", "db-01"), 58.0)
        self.assertEqual(self._sample("server_http_errors_total", "web-01"), 0.0)
        self.assertEqual(self._sample("server_http_errors_total", "db-01"), 0.0)

    def test_simulate_pins_web01_cpu_while_db01_stays_healthy(self) -> None:
        res = self.m.set_metrics(host="web-01", cpu=92.0)
        self.assertEqual(res["cpu_percent"], 92.0)
        self.assertEqual(self._sample("server_cpu_usage_percent", "web-01"), 92.0)
        self.assertEqual(self._sample("server_cpu_usage_percent", "db-01"), 34.0)
        self.m.tick()
        self.assertEqual(self._sample("server_cpu_usage_percent", "web-01"), 92.0)
        self.assertLess(float(self._sample("server_cpu_usage_percent", "db-01")), 40.0)

    def test_reset_restores_healthy_baseline(self) -> None:
        self.m.set_metrics(host="web-01", cpu=95.0, memory=88.0)
        self.m.reset()
        self.assertEqual(self._sample("server_cpu_usage_percent", "web-01"), 28.0)
        self.assertEqual(self._sample("server_memory_usage_percent", "web-01"), 44.0)
        self.assertNotIn("web-01", self.m.pinned_cpu)

    def test_error_counter_increments(self) -> None:
        self.m.set_metrics(host="db-01", cpu=40.0, errors=5)
        self.assertEqual(self._sample("server_http_errors_total", "db-01"), 5.0)
        self.m.set_metrics(host="db-01", cpu=40.0, errors=3)
        self.assertEqual(self._sample("server_http_errors_total", "db-01"), 8.0)

    def test_invalid_host_rejected_by_method_and_pydantic(self) -> None:
        with self.assertRaises(ValueError):
            self.m.set_metrics(host="random-host", cpu=50.0)
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="random-host")

    def test_out_of_range_cpu_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="web-01", cpu=-1.0)
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="web-01", cpu=101.0)

    def test_memory_override_pinned_and_validated(self) -> None:
        self.m.set_metrics(host="db-01", cpu=35.0, memory=86.5)
        self.assertEqual(self._sample("server_memory_usage_percent", "db-01"), 86.5)
        self.m.tick()
        self.assertEqual(self._sample("server_memory_usage_percent", "db-01"), 86.5)
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="db-01", memory=120.0)

    def test_health_and_metrics_endpoints(self) -> None:
        health = sim_app.health()
        self.assertEqual(health["status"], "ok")
        self.assertIn("web-01", health["hosts"])
        self.assertIn("db-01", health["hosts"])
        resp = sim_app.prometheus_metrics()
        self.assertIn(b"server_cpu_usage_percent", resp.body)
        self.assertIn(b"server_http_errors_total", resp.body)


if __name__ == "__main__":
    unittest.main()
