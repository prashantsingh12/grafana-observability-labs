#!/usr/bin/env python3
"""Unit tests for RAG + agent OpenTelemetry spans using InMemorySpanExporter.

Run inside the container:
  docker compose exec app python -m unittest -v test_tracing.py
"""

from __future__ import annotations

import asyncio
import os
import unittest

os.environ["DISABLE_OTLP_EXPORT"] = "true"
os.environ["SIMULATE_BACKGROUND"] = "false"
os.environ["CAPTURE_CONTENT"] = "false"

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

import app as rag_app


class TestRagAgentTracing(unittest.TestCase):
    def setUp(self) -> None:
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider()
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.tracer = self.provider.get_tracer("test-rag-agent")

    def tearDown(self) -> None:
        self.exporter.clear()
        self.provider.shutdown()

    def test_normal_workflow_emits_5_genai_spans_without_raw_prompt(self) -> None:
        secret_question = "My SSN is 123-45-6789, where is my order #ORD-7742?"
        result = asyncio.run(
            rag_app.run_agent_workflow(
                secret_question,
                scenario="normal",
                tracer=self.tracer,
                sleep_scale=0.01,
            )
        )
        spans = self.exporter.get_finished_spans()
        names = [s.name for s in spans]
        self.assertEqual(result["tool_attempts"], 1)
        self.assertEqual(len(spans), 5)
        self.assertIn("invoke_agent support-rag-agent", names)
        self.assertIn("embeddings text-embedding-3-small", names)
        self.assertIn("retrieval policy-vector-store", names)
        self.assertIn("execute_tool lookup_order_status", names)
        self.assertIn("chat gpt-4o-mini", names)
        self.assertIn("#ORD-7742", str(result["reply"]))

        # All child spans must share the parent's trace ID.
        trace_ids = {s.context.trace_id for s in spans}
        self.assertEqual(len(trace_ids), 1)

        # Privacy check: raw prompt must NOT appear in attributes, events, or status text.
        for span in spans:
            for val in (span.attributes or {}).values():
                self.assertNotIn("123-45-6789", str(val))
            for event in span.events:
                self.assertNotIn("123-45-6789", event.name)
                for val in (event.attributes or {}).values():
                    self.assertNotIn("123-45-6789", str(val))
            if span.status.description:
                self.assertNotIn("123-45-6789", span.status.description)

        # Modern GenAI convention checks.
        ret_span = next(s for s in spans if s.name == "retrieval policy-vector-store")
        self.assertEqual(ret_span.attributes.get("gen_ai.data_source.id"), "policy-vector-store")
        self.assertEqual(ret_span.attributes.get("gen_ai.retrieval.top_k"), 3)
        self.assertEqual(
            tuple(ret_span.attributes.get("rag.doc_ids", ())),
            ("policy-returns", "shipping-sla", "faq-refunds"),
        )

        tool_span = next(s for s in spans if s.name == "execute_tool lookup_order_status")
        self.assertTrue(str(tool_span.attributes.get("gen_ai.tool.call.id", "")).startswith("call_"))

        chat_span = next(s for s in spans if s.name == "chat gpt-4o-mini")
        self.assertEqual(chat_span.attributes.get("gen_ai.provider.name"), "simulator")
        self.assertNotIn("gen_ai.system", chat_span.attributes)

    def test_tool_error_emits_error_span_and_successful_retry_span(self) -> None:
        result = asyncio.run(
            rag_app.run_agent_workflow(
                "Where is order #ORD-4821?",
                scenario="tool_error",
                tracer=self.tracer,
                sleep_scale=0.01,
            )
        )
        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 6)
        self.assertEqual(len({s.context.trace_id for s in spans}), 1)

        tool_spans = [s for s in spans if s.name == "execute_tool lookup_order_status"]
        self.assertEqual(result["tool_attempts"], 2)
        self.assertEqual(len(tool_spans), 2)
        self.assertEqual(tool_spans[0].status.status_code, StatusCode.ERROR)
        self.assertEqual(tool_spans[0].attributes.get("error.type"), "UpstreamTimeoutError")
        self.assertEqual(tool_spans[0].attributes.get("tool.retry_attempt"), 1)
        self.assertNotEqual(tool_spans[1].status.status_code, StatusCode.ERROR)
        self.assertEqual(tool_spans[1].attributes.get("tool.retry_attempt"), 2)
        self.assertEqual(tool_spans[1].attributes.get("tool.result.status"), "delivered")

    def test_all_four_scenarios_complete_cleanly(self) -> None:
        for scenario in rag_app.VALID_SCENARIOS:
            with self.subTest(scenario=scenario):
                result = asyncio.run(
                    rag_app.run_agent_workflow(
                        "Check order #ORD-9911 please",
                        scenario=scenario,
                        tracer=self.tracer,
                        sleep_scale=0.01,
                    )
                )
                expected_attempts = 2 if scenario == "tool_error" else 1
                self.assertEqual(result["tool_attempts"], expected_attempts)
                self.assertEqual(len(str(result["trace_id"])), 32)
                self.assertIn("#ORD-9911", str(result["reply"]))

    def test_otlp_endpoint_guard_avoids_double_v1_traces(self) -> None:
        self.assertEqual(
            rag_app._build_traces_endpoint("http://alloy:4318"),
            "http://alloy:4318/v1/traces",
        )
        self.assertEqual(
            rag_app._build_traces_endpoint("http://alloy:4318/"),
            "http://alloy:4318/v1/traces",
        )
        self.assertEqual(
            rag_app._build_traces_endpoint("http://alloy:4318/v1/traces"),
            "http://alloy:4318/v1/traces",
        )


if __name__ == "__main__":
    unittest.main()
