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
        secret_question = "My SSN is 123-45-6789, where is my order?"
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

        # Privacy check: raw prompt must NOT appear in any span attribute by default.
        for span in spans:
            for val in (span.attributes or {}).values():
                self.assertNotIn("123-45-6789", str(val))

        # Modern GenAI convention check (gen_ai.provider.name, not legacy gen_ai.system).
        chat_span = next(s for s in spans if s.name == "chat gpt-4o-mini")
        self.assertEqual(chat_span.attributes.get("gen_ai.provider.name"), "simulator")
        self.assertNotIn("gen_ai.system", chat_span.attributes)

    def test_tool_error_emits_error_span_and_retry_span(self) -> None:
        result = asyncio.run(
            rag_app.run_agent_workflow(
                "Where is order #ORD-4821?",
                scenario="tool_error",
                tracer=self.tracer,
                sleep_scale=0.01,
            )
        )
        spans = self.exporter.get_finished_spans()
        tool_spans = [s for s in spans if s.name == "execute_tool lookup_order_status"]
        self.assertEqual(result["tool_attempts"], 2)
        self.assertEqual(len(tool_spans), 2)
        self.assertEqual(tool_spans[0].status.status_code, StatusCode.ERROR)
        self.assertEqual(tool_spans[0].attributes.get("error.type"), "UpstreamTimeoutError")
        self.assertEqual(tool_spans[1].attributes.get("tool.retry_attempt"), 2)


if __name__ == "__main__":
    unittest.main()
