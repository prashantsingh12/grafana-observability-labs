#!/usr/bin/env python3
"""Unit tests for Lab 20 simulated LiteLLM AI gateway routing, fallbacks & cost metrics.

Run inside the container:
  docker compose exec litellm-gateway python -m unittest -v test_gateway.py
"""

from __future__ import annotations

import os
import unittest

os.environ["SIMULATE_BACKGROUND"] = "false"

from prometheus_client import CollectorRegistry
from pydantic import ValidationError

import app as gw_app


class TestAiGateway(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = CollectorRegistry()
        self.m = gw_app.GatewayMetrics(registry=self.registry)

    def _sample(self, name: str, labels: dict[str, str]) -> float:
        val = self.registry.get_sample_value(name, labels)
        return 0.0 if val is None else float(val)

    def test_normal_completion_records_spend_and_success_metric(self) -> None:
        res = gw_app.route_completion(
            team="support-bot",
            model="gpt-4o",
            prompt="Hello gateway",
            scenario="normal",
            gw_metrics=self.m,
        )
        self.assertEqual(res["status"], "success")
        self.assertFalse(res["fallback_used"])
        self.assertGreater(float(res["cost_usd"]), 0.0)
        self.assertEqual(
            self._sample(
                "litellm_proxy_total_requests_metric_total",
                {
                    "team": "support-bot",
                    "requested_model": "gpt-4o",
                    "served_model": "gpt-4o",
                    "status": "success",
                },
            ),
            1.0,
        )
        self.assertAlmostEqual(
            self._sample(
                "litellm_spend_metric_total",
                {"team": "support-bot", "served_model": "gpt-4o"},
            ),
            float(res["cost_usd"]),
            places=6,
        )

    def test_primary_429_triggers_fallback_metric_and_serves_backup_model(self) -> None:
        res = gw_app.route_completion(
            team="internal-rag",
            model="gpt-4o",
            prompt="Fallback test",
            scenario="primary_429_fallback",
            gw_metrics=self.m,
        )
        self.assertTrue(res["fallback_used"])
        self.assertEqual(res["served_model"], "claude-3-5-sonnet")
        self.assertEqual(res["simulated_http_status"], 429)
        self.assertEqual(
            self._sample(
                "litellm_fallback_events_total",
                {
                    "team": "internal-rag",
                    "requested_model": "gpt-4o",
                    "fallback_model": "claude-3-5-sonnet",
                    "reason": "rate_limit_429",
                },
            ),
            1.0,
        )

    def test_local_fallback_costs_zero_dollars(self) -> None:
        res = gw_app.route_completion(
            team="support-bot",
            model="gpt-4o-mini",
            prompt="Backup to local Ollama",
            scenario="primary_503_fallback",
            gw_metrics=self.m,
        )
        self.assertEqual(res["served_model"], "llama-3.1-8b-local")
        self.assertEqual(res["cost_usd"], 0.0)

    def test_budget_spike_records_high_spend(self) -> None:
        res = gw_app.route_completion(
            team="code-assistant",
            model="gpt-4o",
            prompt="Runaway agent context",
            scenario="budget_spike",
            max_tokens=4500,
            gw_metrics=self.m,
        )
        self.assertGreater(float(res["cost_usd"]), 0.08)

    def test_all_failed_records_error_with_zero_spend(self) -> None:
        res = gw_app.route_completion(
            team="support-bot",
            model="gpt-4o",
            prompt="Total outage",
            scenario="all_failed",
            gw_metrics=self.m,
        )
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["cost_usd"], 0.0)
        self.assertEqual(
            self._sample(
                "litellm_proxy_total_requests_metric_total",
                {
                    "team": "support-bot",
                    "requested_model": "gpt-4o",
                    "served_model": "none",
                    "status": "error",
                },
            ),
            1.0,
        )

    def test_unbounded_team_or_model_rejected(self) -> None:
        with self.assertRaises(ValueError):
            gw_app.route_completion(
                team="random-user-12345",
                model="gpt-4o",
                prompt="hi",
                gw_metrics=self.m,
            )
        with self.assertRaises(ValueError):
            gw_app.route_completion(
                team="support-bot",
                model="unbounded-model-xyz",
                prompt="hi",
                gw_metrics=self.m,
            )

    def test_small_max_tokens_does_not_crash(self) -> None:
        res = gw_app.route_completion(
            team="support-bot",
            model="gpt-4o-mini",
            prompt="Tiny reply",
            scenario="normal",
            max_tokens=25,
            gw_metrics=self.m,
        )
        self.assertEqual(res["status"], "success")
        self.assertLessEqual(int(res["output_tokens"]), 25)

    def test_budget_spike_small_max_tokens_and_local_llama_stays_zero_cost(self) -> None:
        r_small = gw_app.route_completion(
            team="code-assistant",
            model="gpt-4o",
            prompt="Short spike test",
            scenario="budget_spike",
            max_tokens=512,
            gw_metrics=self.m,
        )
        self.assertLessEqual(int(r_small["output_tokens"]), 512)
        self.assertGreaterEqual(int(r_small["output_tokens"]), 1)

        r_local = gw_app.route_completion(
            team="code-assistant",
            model="llama-3.1-8b-local",
            prompt="Local model spike test",
            scenario="budget_spike",
            max_tokens=4500,
            gw_metrics=self.m,
        )
        self.assertEqual(r_local["served_model"], "llama-3.1-8b-local")
        self.assertEqual(r_local["cost_usd"], 0.0)
        self.assertFalse(r_local["fallback_used"])

    def test_deployment_state_and_histogram_count_recorded(self) -> None:
        gw_app.route_completion("support-bot", "gpt-4o", "fb", "primary_429_fallback", gw_metrics=self.m)
        self.assertEqual(self._sample("litellm_deployment_state", {"model": "gpt-4o"}), 1.0)
        gw_app.route_completion("support-bot", "gpt-4o", "down", "all_failed", gw_metrics=self.m)
        self.assertEqual(self._sample("litellm_deployment_state", {"model": "gpt-4o"}), 2.0)
        gw_app.route_completion("support-bot", "gpt-4o", "ok", "normal", gw_metrics=self.m)
        self.assertEqual(self._sample("litellm_deployment_state", {"model": "gpt-4o"}), 0.0)
        self.assertEqual(
            self._sample(
                "litellm_request_total_latency_metric_seconds_count",
                {"served_model": "gpt-4o"},
            ),
            1.0,
        )

    def test_health_and_metrics_endpoints_and_validation(self) -> None:
        health = gw_app.health()
        self.assertEqual(health["status"], "ok")
        resp = gw_app.prometheus_metrics()
        self.assertIn(b"litellm_spend_metric_total", resp.body)
        with self.assertRaises(ValidationError):
            gw_app.CompletionRequest(team="unknown-team")
        with self.assertRaises(ValidationError):
            gw_app.CompletionRequest(model="unknown-model")
        with self.assertRaises(ValidationError):
            gw_app.CompletionRequest(max_tokens=0)

    def test_counters_preinitialized_to_zero(self) -> None:
        self.assertEqual(
            self.registry.get_sample_value(
                "litellm_fallback_events_total",
                {
                    "team": "support-bot",
                    "requested_model": "gpt-4o",
                    "fallback_model": "claude-3-5-sonnet",
                    "reason": "rate_limit_429",
                },
            ),
            0.0,
        )
        self.assertEqual(
            self.registry.get_sample_value(
                "litellm_spend_metric_total",
                {"team": "code-assistant", "served_model": "gpt-4o"},
            ),
            0.0,
        )
        self.assertEqual(
            self.registry.get_sample_value(
                "litellm_proxy_total_requests_metric_total",
                {
                    "team": "support-bot",
                    "requested_model": "gpt-4o",
                    "served_model": "gpt-4o",
                    "status": "success",
                },
            ),
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
