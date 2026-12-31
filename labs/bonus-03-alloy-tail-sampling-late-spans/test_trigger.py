"""Stdlib unit tests for Bonus Lab 3 trigger.py."""

from __future__ import annotations

import base64
import unittest

import trigger


class TriggerHelpersTest(unittest.TestCase):
    def test_target_pair_preserves_parent_and_short_timestamps(self) -> None:
        tid, root_sid, root, child = trigger._target_pair("late-displaced", "abcd1234")
        self.assertEqual(len(tid), 32)
        self.assertEqual(len(root_sid), 16)
        self.assertEqual(root["traceId"], tid)
        self.assertEqual(child["traceId"], tid)
        self.assertEqual(root["spanId"], root_sid)
        self.assertEqual(child["parentSpanId"], root_sid)
        self.assertNotIn("parentSpanId", root)
        self.assertEqual(root["status"]["code"], 1)
        self.assertEqual(child["status"]["code"], 2)

        root_dur_ms = (int(root["endTimeUnixNano"]) - int(root["startTimeUnixNano"])) / 1_000_000
        child_dur_ms = (int(child["endTimeUnixNano"]) - int(child["startTimeUnixNano"])) / 1_000_000
        self.assertEqual(root_dur_ms, 40.0)
        self.assertEqual(child_dur_ms, 30.0)
        self.assertGreaterEqual(int(child["startTimeUnixNano"]), int(root["startTimeUnixNano"]))
        self.assertLessEqual(int(child["endTimeUnixNano"]), int(root["endTimeUnixNano"]))

    def test_build_otlp_payload_structure(self) -> None:
        _, _, root, _ = trigger._target_pair("on-time", "run1")
        payload = trigger.build_otlp_payload("orders-api", [root])
        rs = payload["resourceSpans"]
        self.assertEqual(len(rs), 1)
        attrs = rs[0]["resource"]["attributes"]
        self.assertEqual(attrs[0]["key"], "service.name")
        self.assertEqual(attrs[0]["value"]["stringValue"], "orders-api")
        self.assertEqual(rs[0]["scopeSpans"][0]["spans"][0]["traceId"], root["traceId"])

    def test_parse_prometheus_metrics_and_sum(self) -> None:
        raw = """
        # HELP otelcol_processor_tail_sampling_global_count_traces_sampled_total Count
        # TYPE otelcol_processor_tail_sampling_global_count_traces_sampled_total counter
        otelcol_processor_tail_sampling_global_count_traces_sampled_total{component_id="otelcol.processor.tail_sampling.with_cache",sampled="false"} 3
        otelcol_processor_tail_sampling_global_count_traces_sampled_total{component_id="otelcol.processor.tail_sampling.with_cache",sampled="true"} 1
        otelcol_processor_tail_sampling_early_releases_from_cache_decision_total{component_id="otelcol.processor.tail_sampling.with_cache",sampled="false"} 2
        """
        samples = trigger.parse_prometheus_metrics(raw)
        self.assertEqual(
            trigger.metric_sum(
                samples,
                "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
                component="with_cache",
                extra_labels={"sampled": "false"},
            ),
            3.0,
        )
        self.assertEqual(
            trigger.metric_sum(
                samples,
                "otelcol_processor_tail_sampling_early_releases_from_cache_decision_total",
                component="with_cache",
                extra_labels={"sampled": "false"},
            ),
            2.0,
        )

    def test_extract_tempo_spans_handles_base64_and_hex(self) -> None:
        tid_hex = "0123456789abcdef0123456789abcdef"
        root_hex = "1111222233334444"
        child_hex = "5555666677778888"
        tid_b64 = base64.b64encode(bytes.fromhex(tid_hex)).decode("ascii")
        root_b64 = base64.b64encode(bytes.fromhex(root_hex)).decode("ascii")
        child_b64 = base64.b64encode(bytes.fromhex(child_hex)).decode("ascii")

        tempo_b64 = {
            "batches": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "traceId": tid_b64,
                                    "spanId": child_b64,
                                    "parentSpanId": root_b64,
                                    "name": "payment.settle_async",
                                    "status": {"code": "STATUS_CODE_ERROR"},
                                }
                            ]
                        }
                    ]
                }
            ]
        }
        spans = trigger.extract_tempo_spans(tempo_b64)
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0]["trace_id"], tid_hex)
        self.assertEqual(spans[0]["span_id"], child_hex)
        self.assertEqual(spans[0]["parent_span_id"], root_hex)
        self.assertTrue(spans[0]["is_error"])

        tempo_hex = {
            "batches": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "traceId": tid_hex,
                                    "spanId": root_hex,
                                    "name": "orders.checkout",
                                    "status": {"code": 1},
                                }
                            ]
                        }
                    ]
                }
            ]
        }
        hex_spans = trigger.extract_tempo_spans(tempo_hex)
        self.assertEqual(hex_spans[0]["trace_id"], tid_hex)
        self.assertEqual(hex_spans[0]["parent_span_id"], "")
        self.assertFalse(hex_spans[0]["is_error"])


if __name__ == "__main__":
    unittest.main()
