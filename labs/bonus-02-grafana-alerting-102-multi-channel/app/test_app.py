#!/usr/bin/env python3
"""Unit tests for Bonus Lab 2 two-host simulator."""

from __future__ import annotations

import os
import unittest

os.environ["SIMULATE_BACKGROUND"] = "false"

from prometheus_client import CollectorRegistry
from pydantic import ValidationError

import app as sim_app


class TestMultiChannelSimulator(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = CollectorRegistry()
        self.m = sim_app.HostMetrics(registry=self.registry)

    def _sample(self, name: str, host: str) -> float | None:
        return self.registry.get_sample_value(name, {"host": host, "env": sim_app.ENV})

    def test_initial_baseline(self) -> None:
        self.assertEqual(self._sample("server_memory_usage_percent", "web-mumbai-01"), 62.0)
        self.assertEqual(self._sample("server_memory_usage_percent", "db-london-01"), 58.0)
        self.assertEqual(self._sample("server_cpu_usage_percent", "web-mumbai-01"), 28.0)
        self.assertEqual(self._sample("server_cpu_usage_percent", "db-london-01"), 32.0)

    def test_spike_pins_mumbai_to_93_40_while_london_stays_healthy(self) -> None:
        res = self.m.set_metrics(host="web-mumbai-01", memory=93.40)
        self.assertEqual(res["memory_percent"], 93.40)
        self.assertEqual(self._sample("server_memory_usage_percent", "web-mumbai-01"), 93.40)
        self.assertEqual(self._sample("server_memory_usage_percent", "db-london-01"), 58.0)
        self.m.tick()
        self.assertEqual(self._sample("server_memory_usage_percent", "web-mumbai-01"), 93.40)
        self.assertLess(float(self._sample("server_memory_usage_percent", "db-london-01")), 65.0)

    def test_natural_recovery_to_84_19(self) -> None:
        self.m.set_metrics(host="web-mumbai-01", memory=93.40)
        res = self.m.set_metrics(host="web-mumbai-01", memory=84.19)
        self.assertEqual(res["memory_percent"], 84.19)
        self.assertEqual(self._sample("server_memory_usage_percent", "web-mumbai-01"), 84.19)

    def test_reset_restores_baseline(self) -> None:
        self.m.set_metrics(host="web-mumbai-01", memory=93.40, cpu=88.0)
        self.m.reset()
        self.assertEqual(self._sample("server_memory_usage_percent", "web-mumbai-01"), 62.0)
        self.assertEqual(self._sample("server_cpu_usage_percent", "web-mumbai-01"), 28.0)
        self.assertFalse(self.m.current_state()["web-mumbai-01"]["pinned"])

    def test_invalid_host_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.m.set_metrics(host="random-host", memory=90.0)
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="random-host")

    def test_out_of_range_memory_or_cpu_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="web-mumbai-01", memory=-1.0)
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="web-mumbai-01", memory=101.0)
        with self.assertRaises(ValidationError):
            sim_app.SimulateRequest(host="web-mumbai-01", cpu=120.0)

    def test_cpu_override_pinned(self) -> None:
        self.m.set_metrics(host="db-london-01", memory=60.0, cpu=77.5)
        self.m.tick()
        self.assertEqual(self._sample("server_cpu_usage_percent", "db-london-01"), 77.5)
        self.assertTrue(self.m.current_state()["db-london-01"]["pinned"])

    def test_health_and_metrics_endpoints(self) -> None:
        h = sim_app.health()
        self.assertEqual(h["status"], "ok")
        self.assertIn("web-mumbai-01", h["hosts"])
        self.assertIn("db-london-01", h["hosts"])
        resp = sim_app.prometheus_metrics()
        self.assertIn(b"server_memory_usage_percent", resp.body)


if __name__ == "__main__":
    unittest.main()
