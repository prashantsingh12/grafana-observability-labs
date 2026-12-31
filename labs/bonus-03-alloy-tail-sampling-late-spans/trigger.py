#!/usr/bin/env python3
"""Send deterministic OTLP/HTTP traces across 5 Alloy tail-sampling pipelines and verify Tempo + metrics.

Pure Python stdlib (zero pip dependencies). Built for Bonus Lab 3:
"When Tail Sampling Fails: Investigating Late-Arriving Error Spans in Grafana Alloy"
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

COMPONENT_PREFIX = "otelcol.processor.tail_sampling."
METRIC_LINE_RE = re.compile(
    r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|NaN|[+-]?Inf)$'
)
LABEL_RE = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:\\.|[^"\\])*)"')

SCENARIO_ORDER = (
    "on-time",
    "late-resident",
    "late-displaced",
    "late-cached",
    "tuned-wait",
    "early-eviction",
)


@dataclass
class ScenarioResult:
    scenario: str
    pipeline: str
    trace_id: str
    expected_spans: int
    actual_spans: int
    orphan: bool
    metric_proof: str
    status: str  # PASS | FAIL


def new_trace_id() -> str:
    return secrets.token_hex(16)


def new_span_id() -> str:
    return secrets.token_hex(8)


def _attr(key: str, value: str | int) -> dict[str, object]:
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": str(value)}}
    return {"key": key, "value": {"stringValue": value}}


def build_span(
    *,
    trace_id: str,
    span_id: str,
    name: str,
    start_ns: int,
    end_ns: int,
    kind: int,
    status_code: int,
    status_message: str = "",
    parent_span_id: str = "",
    attributes: dict[str, str | int] | None = None,
) -> dict[str, object]:
    """Build a single OTLP/HTTP JSON span object."""
    span: dict[str, object] = {
        "traceId": trace_id,
        "spanId": span_id,
        "name": name,
        "kind": kind,
        "startTimeUnixNano": str(start_ns),
        "endTimeUnixNano": str(end_ns),
        "status": {"code": status_code},
    }
    if status_message:
        span["status"] = {"code": status_code, "message": status_message}
    if parent_span_id:
        span["parentSpanId"] = parent_span_id
    if attributes:
        span["attributes"] = [_attr(k, v) for k, v in attributes.items()]
    return span


def build_otlp_payload(service_name: str, spans: list[dict[str, object]]) -> dict[str, object]:
    """Wrap OTLP spans in a valid ExportTraceServiceRequest JSON envelope."""
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        _attr("service.name", service_name),
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "bonus-lab-3-trigger"},
                        "spans": spans,
                    }
                ],
            }
        ]
    }


def _id_to_hex(raw: str | None) -> str:
    """Normalize Tempo JSON trace/span IDs (base64 or hex) to lowercase hex."""
    if not raw:
        return ""
    if re.fullmatch(r"[0-9a-fA-F]+", raw) and len(raw) in (16, 32):
        return raw.lower()
    try:
        decoded = base64.b64decode(raw, validate=True)
        return decoded.hex()
    except Exception:
        return raw.lower()


def extract_tempo_spans(trace_json: dict[str, object]) -> list[dict[str, object]]:
    """Flatten Tempo's /api/traces/{traceId} response into normalized span dicts."""
    result: list[dict[str, object]] = []
    batches = trace_json.get("batches")
    if not isinstance(batches, list):
        return result
    for batch in batches:
        if not isinstance(batch, dict):
            continue
        scope_spans = batch.get("scopeSpans") or batch.get("instrumentationLibrarySpans") or []
        if not isinstance(scope_spans, list):
            continue
        for scope in scope_spans:
            if not isinstance(scope, dict):
                continue
            spans = scope.get("spans") or []
            if not isinstance(spans, list):
                continue
            for span in spans:
                if not isinstance(span, dict):
                    continue
                status = span.get("status") if isinstance(span.get("status"), dict) else {}
                raw_code = status.get("code", 0)
                is_error = raw_code in (2, "STATUS_CODE_ERROR", "ERROR")
                result.append(
                    {
                        "trace_id": _id_to_hex(str(span.get("traceId", ""))),
                        "span_id": _id_to_hex(str(span.get("spanId", ""))),
                        "parent_span_id": _id_to_hex(str(span.get("parentSpanId", ""))),
                        "name": str(span.get("name", "")),
                        "is_error": is_error,
                    }
                )
    return result


def parse_prometheus_metrics(text: str) -> list[tuple[str, dict[str, str], float]]:
    """Parse Prometheus exposition format into (metric_name, labels, value) tuples."""
    samples: list[tuple[str, dict[str, str], float]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = METRIC_LINE_RE.match(stripped)
        if not match:
            continue
        name, raw_labels, raw_val = match.groups()
        labels: dict[str, str] = {}
        if raw_labels:
            for lk, lv in LABEL_RE.findall(raw_labels):
                labels[lk] = lv.replace(r'\"', '"').replace(r"\\", "\\")
        try:
            value = float(raw_val)
        except ValueError:
            continue
        samples.append((name, labels, value))
    return samples


def metric_sum(
    samples: list[tuple[str, dict[str, str], float]],
    metric_name: str,
    *,
    component: str,
    extra_labels: dict[str, str] | None = None,
) -> float:
    target_id = f"{COMPONENT_PREFIX}{component}"
    total = 0.0
    for name, labels, value in samples:
        if name != metric_name:
            continue
        if labels.get("component_id") != target_id:
            continue
        if extra_labels and any(labels.get(k) != v for k, v in extra_labels.items()):
            continue
        total += value
    return total


class LabClient:
    def __init__(self, otlp_host: str, alloy_url: str, tempo_url: str) -> None:
        self.otlp_host = otlp_host
        self.alloy_url = alloy_url.rstrip("/")
        self.tempo_url = tempo_url.rstrip("/")

    def send_spans(self, port: int, service_name: str, spans: list[dict[str, object]]) -> None:
        url = f"http://{self.otlp_host}:{port}/v1/traces"
        body = json.dumps(build_otlp_payload(service_name, spans)).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status not in (200, 202, 204):
                raise RuntimeError(f"Unexpected OTLP HTTP status {resp.status} from {url}")
            resp.read()

    def scrape_alloy_metrics(self) -> list[tuple[str, dict[str, str], float]]:
        req = urllib.request.Request(f"{self.alloy_url}/metrics", method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return parse_prometheus_metrics(resp.read().decode("utf-8"))

    def get_tempo_trace(self, trace_id: str) -> list[dict[str, object]] | None:
        url = f"{self.tempo_url}/api/traces/{trace_id}"
        req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return extract_tempo_spans(data)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise

    def wait_for_metric_delta(
        self,
        metric_name: str,
        *,
        component: str,
        baseline: float,
        min_delta: float = 1.0,
        timeout: float = 15.0,
        extra_labels: dict[str, str] | None = None,
    ) -> tuple[float, bool]:
        deadline = time.monotonic() + timeout
        last = baseline
        while time.monotonic() < deadline:
            samples = self.scrape_alloy_metrics()
            last = metric_sum(samples, metric_name, component=component, extra_labels=extra_labels)
            if last - baseline >= min_delta:
                return last, True
            time.sleep(0.25)
        return last, False

    def wait_for_tempo_spans(
        self,
        trace_id: str,
        *,
        expected_min: int = 1,
        timeout: float = 12.0,
    ) -> list[dict[str, object]]:
        deadline = time.monotonic() + timeout
        last: list[dict[str, object]] = []
        while time.monotonic() < deadline:
            spans = self.get_tempo_trace(trace_id)
            if spans is not None:
                last = spans
                if len(spans) >= expected_min:
                    return spans
            time.sleep(0.4)
        return last

    def send_healthy_batch(
        self,
        port: int,
        scenario: str,
        run_id: str,
        count: int,
        start_req_num: int,
    ) -> None:
        if count <= 0:
            return
        now_ns = time.time_ns()
        spans: list[dict[str, object]] = []
        for idx in range(count):
            req_num = start_req_num + idx
            tid = new_trace_id()
            sid = new_span_id()
            start = now_ns + idx * 1_000_000
            spans.append(
                build_span(
                    trace_id=tid,
                    span_id=sid,
                    name="orders.checkout",
                    start_ns=start,
                    end_ns=start + 25_000_000,  # 25ms OK
                    kind=2,
                    status_code=1,
                    attributes={
                        "lab.scenario": scenario,
                        "lab.run_id": run_id,
                        "lab.request_number": req_num,
                        "lab.role": "healthy",
                    },
                )
            )
        self.send_spans(port, "orders-api", spans)


def _target_pair(scenario: str, run_id: str) -> tuple[str, str, dict[str, object], dict[str, object]]:
    """Create a 40ms OK root span and a 30ms ERROR child span sharing trace_id."""
    trace_id = new_trace_id()
    root_span_id = new_span_id()
    child_span_id = new_span_id()
    t0_ns = time.time_ns()
    common_attrs: dict[str, str | int] = {
        "lab.scenario": scenario,
        "lab.run_id": run_id,
        "lab.request_number": 1,
        "lab.role": "target",
    }
    root = build_span(
        trace_id=trace_id,
        span_id=root_span_id,
        name="orders.checkout",
        start_ns=t0_ns,
        end_ns=t0_ns + 40_000_000,  # 40ms OK
        kind=2,
        status_code=1,
        attributes={**common_attrs, "http.status_code": 200},
    )
    # Child timestamps stay inside the 40ms root span; only OTLP delivery is delayed!
    child = build_span(
        trace_id=trace_id,
        span_id=child_span_id,
        parent_span_id=root_span_id,
        name="payment.settle_async",
        start_ns=t0_ns + 5_000_000,
        end_ns=t0_ns + 35_000_000,  # 30ms ERROR
        kind=3,
        status_code=2,
        status_message="payment gateway timeout",
        attributes={**common_attrs, "error.type": "TimeoutError"},
    )
    return trace_id, root_span_id, root, child


def _sleep_until(target_monotonic: float) -> None:
    remaining = target_monotonic - time.monotonic()
    if remaining > 0:
        time.sleep(remaining)


def run_on_time(client: LabClient, port: int, run_id: str) -> ScenarioResult:
    scenario = "on-time"
    pipeline = "baseline"
    tid, root_sid, root, child = _target_pair(scenario, run_id)
    print(f"\n[{scenario}] Sending target root OK + 29 healthy traces to {pipeline} (:{port}), child ERROR at t=+1.0s...")
    t0 = time.monotonic()
    client.send_spans(port, "orders-api", [root])
    client.send_healthy_batch(port, scenario, run_id, 29, start_req_num=2)
    _sleep_until(t0 + 1.0)
    client.send_spans(port, "payment-worker", [child])

    spans = client.wait_for_tempo_spans(tid, expected_min=2, timeout=14.0)
    has_root = any(s["span_id"] == root_sid for s in spans)
    has_err = any(s["is_error"] and s["parent_span_id"] == root_sid for s in spans)
    ok = len(spans) == 2 and has_root and has_err
    return ScenarioResult(
        scenario=scenario,
        pipeline=pipeline,
        trace_id=tid,
        expected_spans=2,
        actual_spans=len(spans),
        orphan=False,
        metric_proof="error arrived before 5s window",
        status="PASS" if ok else "FAIL",
    )


def run_late_resident(client: LabClient, port: int, run_id: str) -> ScenarioResult:
    scenario = "late-resident"
    pipeline = "baseline"
    tid, _, root, child = _target_pair(scenario, run_id)
    before = client.scrape_alloy_metrics()
    base_unsampled = metric_sum(
        before,
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        extra_labels={"sampled": "false"},
    )
    base_late = metric_sum(
        before,
        "otelcol_processor_tail_sampling_sampling_late_span_age_seconds_count",
        component=pipeline,
    )
    print(f"\n[{scenario}] Sending target root OK to {pipeline} (:{port}, num_traces=50000, no cache)...")
    t0 = time.monotonic()
    client.send_spans(port, "orders-api", [root])
    unsampled_after, unsampled_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        baseline=base_unsampled,
        extra_labels={"sampled": "false"},
        timeout=12.0,
    )
    if not unsampled_ok:
        return ScenarioResult(
            scenario=scenario,
            pipeline=pipeline,
            trace_id=tid,
            expected_spans=0,
            actual_spans=0,
            orphan=False,
            metric_proof="timeout waiting for initial NotSampled decision",
            status="FAIL",
        )
    client.send_healthy_batch(port, scenario, run_id, 29, start_req_num=2)
    _sleep_until(t0 + 8.5)
    print(f"[{scenario}] Sending delayed ERROR child at t=+{time.monotonic() - t0:.1f}s (decision still resident in idToTrace)...")
    client.send_spans(port, "payment-worker", [child])

    late_after, late_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_sampling_late_span_age_seconds_count",
        component=pipeline,
        baseline=base_late,
        timeout=5.0,
    )
    time.sleep(2.5)
    spans = client.get_tempo_trace(tid) or []
    late_delta = int(late_after - base_late)
    ok = len(spans) == 0 and unsampled_ok and late_ok and late_delta >= 1
    return ScenarioResult(
        scenario=scenario,
        pipeline=pipeline,
        trace_id=tid,
        expected_spans=0,
        actual_spans=len(spans),
        orphan=False,
        metric_proof=f"dropped_stub_kept; late_span_age_count +{late_delta}",
        status="PASS" if ok else "FAIL",
    )


def run_late_displaced(client: LabClient, port: int, run_id: str) -> ScenarioResult:
    scenario = "late-displaced"
    pipeline = "no_cache"
    tid, root_sid, root, child = _target_pair(scenario, run_id)
    before = client.scrape_alloy_metrics()
    base_unsampled = metric_sum(
        before,
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        extra_labels={"sampled": "false"},
    )
    print(f"\n[{scenario}] Sending target root OK to {pipeline} (:{port}, num_traces=10, no cache)...")
    t0 = time.monotonic()
    client.send_spans(port, "orders-api", [root])
    _, unsampled_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        baseline=base_unsampled,
        extra_labels={"sampled": "false"},
        timeout=12.0,
    )
    if not unsampled_ok:
        return ScenarioResult(
            scenario=scenario,
            pipeline=pipeline,
            trace_id=tid,
            expected_spans=1,
            actual_spans=0,
            orphan=False,
            metric_proof="timeout waiting for initial NotSampled decision",
            status="FAIL",
        )
    # Roll over num_traces=10 with 12 distinct healthy traces to displace the NotSampled stub.
    client.send_healthy_batch(port, scenario, run_id, 12, start_req_num=2)
    _sleep_until(t0 + 8.5)
    mid = client.scrape_alloy_metrics()
    mid_new = metric_sum(
        mid,
        "otelcol_processor_tail_sampling_new_trace_id_received_total",
        component=pipeline,
    )
    print(f"[{scenario}] Sending delayed ERROR child at t=+{time.monotonic() - t0:.1f}s (after stub displacement)...")
    client.send_spans(port, "payment-worker", [child])

    after_child_new, new_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_new_trace_id_received_total",
        component=pipeline,
        baseline=mid_new,
        timeout=5.0,
    )
    spans = client.wait_for_tempo_spans(tid, expected_min=1, timeout=14.0)
    # Send remaining 17 healthy traces to complete Corrigan's 30 requests for this scenario.
    client.send_healthy_batch(port, scenario, run_id, 17, start_req_num=14)
    new_delta = int(after_child_new - mid_new)
    is_orphan = len(spans) == 1 and spans[0]["is_error"] and spans[0]["parent_span_id"] == root_sid
    ok = is_orphan and new_ok and new_delta >= 1
    return ScenarioResult(
        scenario=scenario,
        pipeline=pipeline,
        trace_id=tid,
        expected_spans=1,
        actual_spans=len(spans),
        orphan=is_orphan,
        metric_proof=f"new_trace_id +{new_delta} (re-evaluated as new trace)",
        status="PASS" if ok else "FAIL",
    )


def run_late_cached(client: LabClient, port: int, run_id: str) -> ScenarioResult:
    scenario = "late-cached"
    pipeline = "with_cache"
    tid, _, root, child = _target_pair(scenario, run_id)
    before = client.scrape_alloy_metrics()
    base_unsampled = metric_sum(
        before,
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        extra_labels={"sampled": "false"},
    )
    base_cache_drop = metric_sum(
        before,
        "otelcol_processor_tail_sampling_early_releases_from_cache_decision_total",
        component=pipeline,
        extra_labels={"sampled": "false"},
    )
    print(f"\n[{scenario}] Sending target root OK to {pipeline} (:{port}, num_traces=10, non_sampled_cache=1000)...")
    t0 = time.monotonic()
    client.send_spans(port, "orders-api", [root])
    _, unsampled_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        baseline=base_unsampled,
        extra_labels={"sampled": "false"},
        timeout=12.0,
    )
    if not unsampled_ok:
        return ScenarioResult(
            scenario=scenario,
            pipeline=pipeline,
            trace_id=tid,
            expected_spans=0,
            actual_spans=0,
            orphan=False,
            metric_proof="timeout waiting for initial NotSampled decision",
            status="FAIL",
        )
    # Same rollover pressure (12 traces > num_traces=10) as late-displaced.
    client.send_healthy_batch(port, scenario, run_id, 12, start_req_num=2)
    _sleep_until(t0 + 8.5)
    print(f"[{scenario}] Sending delayed ERROR child at t=+{time.monotonic() - t0:.1f}s (expect non_sampled_cache hit)...")
    client.send_spans(port, "payment-worker", [child])

    cache_after, cache_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_early_releases_from_cache_decision_total",
        component=pipeline,
        baseline=base_cache_drop,
        extra_labels={"sampled": "false"},
        timeout=5.0,
    )
    time.sleep(2.5)
    client.send_healthy_batch(port, scenario, run_id, 17, start_req_num=14)
    spans = client.get_tempo_trace(tid) or []
    cache_delta = int(cache_after - base_cache_drop)
    ok = len(spans) == 0 and cache_ok and cache_delta >= 1
    return ScenarioResult(
        scenario=scenario,
        pipeline=pipeline,
        trace_id=tid,
        expected_spans=0,
        actual_spans=len(spans),
        orphan=False,
        metric_proof=f"cache_drop(sampled=false) +{cache_delta}",
        status="PASS" if ok else "FAIL",
    )


def run_tuned_wait(client: LabClient, port: int, run_id: str) -> ScenarioResult:
    scenario = "tuned-wait"
    pipeline = "tuned_wait"
    tid, root_sid, root, child = _target_pair(scenario, run_id)
    print(f"\n[{scenario}] Sending target root OK + 29 healthy traces to {pipeline} (:{port}, decision_wait=12s)...")
    t0 = time.monotonic()
    client.send_spans(port, "orders-api", [root])
    client.send_healthy_batch(port, scenario, run_id, 29, start_req_num=2)
    _sleep_until(t0 + 8.5)
    print(f"[{scenario}] Sending delayed ERROR child at t=+{time.monotonic() - t0:.1f}s (inside 12s window)...")
    client.send_spans(port, "payment-worker", [child])

    spans = client.wait_for_tempo_spans(tid, expected_min=2, timeout=16.0)
    has_root = any(s["span_id"] == root_sid for s in spans)
    has_err = any(s["is_error"] and s["parent_span_id"] == root_sid for s in spans)
    ok = len(spans) == 2 and has_root and has_err
    return ScenarioResult(
        scenario=scenario,
        pipeline=pipeline,
        trace_id=tid,
        expected_spans=2,
        actual_spans=len(spans),
        orphan=False,
        metric_proof="error arrived before 12s window",
        status="PASS" if ok else "FAIL",
    )


def run_early_eviction(client: LabClient, port: int, run_id: str) -> ScenarioResult:
    scenario = "early-eviction"
    pipeline = "early_eviction"
    tid, _, root, child = _target_pair(scenario, run_id)
    before = client.scrape_alloy_metrics()
    base_evicted = metric_sum(
        before,
        "otelcol_processor_tail_sampling_sampling_trace_dropped_too_early_total",
        component=pipeline,
    )
    base_sampled_true = metric_sum(
        before,
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        extra_labels={"sampled": "true"},
    )
    print(f"\n[{scenario}] Sending target root OK + ON-TIME ERROR child + 29 healthy burst to {pipeline} (:{port}, num_traces=2, wait=12s)...")
    t0 = time.monotonic()
    client.send_spans(port, "orders-api", [root])
    time.sleep(0.5)
    client.send_spans(port, "payment-worker", [child])
    # Flood 29 distinct healthy traces while wait=12s holds only 2 slots (30 - 2 = 28 evictions expected).
    client.send_healthy_batch(port, scenario, run_id, 29, start_req_num=2)

    evicted_after, evicted_ok = client.wait_for_metric_delta(
        "otelcol_processor_tail_sampling_sampling_trace_dropped_too_early_total",
        component=pipeline,
        baseline=base_evicted,
        min_delta=28.0,
        timeout=20.0,
    )
    # Wait past the full 12s decision window (+ ticker margin) before asserting 0 kept traces.
    _sleep_until(t0 + 13.5)
    after = client.scrape_alloy_metrics()
    sampled_true_after = metric_sum(
        after,
        "otelcol_processor_tail_sampling_global_count_traces_sampled_total",
        component=pipeline,
        extra_labels={"sampled": "true"},
    )
    spans = client.get_tempo_trace(tid) or []
    evicted_delta = int(evicted_after - base_evicted)
    sampled_true_delta = int(sampled_true_after - base_sampled_true)
    ok = evicted_ok and evicted_delta >= 28 and sampled_true_delta == 0 and len(spans) == 0
    return ScenarioResult(
        scenario=scenario,
        pipeline=pipeline,
        trace_id=tid,
        expected_spans=0,
        actual_spans=len(spans),
        orphan=False,
        metric_proof=f"dropped_too_early +{evicted_delta}; sampled_true +{sampled_true_delta}",
        status="PASS" if ok else "FAIL",
    )


def print_summary(results: list[ScenarioResult]) -> None:
    print("\n" + "=" * 112)
    print(f"{'SCENARIO':<16} {'PIPELINE':<15} {'TRACE ID':<34} {'SPANS':<9} {'STATUS':<7} PROOF")
    print("-" * 112)
    for r in results:
        span_col = f"{r.actual_spans}/{r.expected_spans}"
        if r.orphan:
            span_col += "*"
        print(f"{r.scenario:<16} {r.pipeline:<15} {r.trace_id:<34} {span_col:<9} {r.status:<7} {r.metric_proof}")
    print("=" * 112)
    print("* = orphan ERROR span (retains parent_span_id, but the referenced parent span is missing from Tempo)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Bonus Lab 3: Alloy tail-sampling late-span verifier.")
    parser.add_argument(
        "--scenario",
        choices=("all", *SCENARIO_ORDER),
        default="all",
        help="Scenario to run (default: all 6).",
    )
    parser.add_argument("--alloy-url", default="http://127.0.0.1:12345")
    parser.add_argument("--tempo-url", default="http://127.0.0.1:3200")
    parser.add_argument("--otlp-host", default="127.0.0.1")
    parser.add_argument("--baseline-port", type=int, default=4318)
    parser.add_argument("--no-cache-port", type=int, default=4319)
    parser.add_argument("--with-cache-port", type=int, default=4320)
    parser.add_argument("--tuned-port", type=int, default=4321)
    parser.add_argument("--evict-port", type=int, default=4322)
    args = parser.parse_args()

    client = LabClient(args.otlp_host, args.alloy_url, args.tempo_url)
    run_id = secrets.token_hex(4)
    print(f"Bonus Lab 3 run_id={run_id}")

    runners = {
        "on-time": lambda: run_on_time(client, args.baseline_port, run_id),
        "late-resident": lambda: run_late_resident(client, args.baseline_port, run_id),
        "late-displaced": lambda: run_late_displaced(client, args.no_cache_port, run_id),
        "late-cached": lambda: run_late_cached(client, args.with_cache_port, run_id),
        "tuned-wait": lambda: run_tuned_wait(client, args.tuned_port, run_id),
        "early-eviction": lambda: run_early_eviction(client, args.evict_port, run_id),
    }

    selected = SCENARIO_ORDER if args.scenario == "all" else (args.scenario,)
    results: list[ScenarioResult] = []
    try:
        for name in selected:
            res = runners[name]()
            results.append(res)
            print(f"  -> {res.scenario}: {res.status} (trace_id={res.trace_id}, spans={res.actual_spans}/{res.expected_spans}, {res.metric_proof})")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"Error talking to lab services: {exc}", file=sys.stderr)
        return 1

    print_summary(results)
    return 0 if all(r.status == "PASS" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
