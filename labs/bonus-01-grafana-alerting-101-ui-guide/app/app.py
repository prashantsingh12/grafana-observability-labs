"""Minimal two-host server simulator for Bonus Lab 1: Grafana Alerting 101 UI Guide."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
import random
from typing import Literal

from fastapi import FastAPI
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    REGISTRY,
    generate_latest,
)
from pydantic import BaseModel, Field
from starlette.responses import Response

HOSTS: tuple[str, ...] = ("web-01", "db-01")
ENV = "prod"

BASELINE_CPU: dict[str, float] = {
    "web-01": 28.0,
    "db-01": 34.0,
}
BASELINE_MEMORY: dict[str, float] = {
    "web-01": 44.0,
    "db-01": 58.0,
}

SIMULATE_BACKGROUND = os.getenv("SIMULATE_BACKGROUND", "true").strip().lower() == "true"


class ServerMetrics:
    """Low-cardinality Prometheus metrics for two simulated production hosts."""

    def __init__(self, registry: CollectorRegistry = REGISTRY) -> None:
        self.registry = registry
        self.cpu_percent = Gauge(
            "server_cpu_usage_percent",
            "Simulated server CPU utilization percentage (0-100).",
            ["host", "env"],
            registry=registry,
        )
        self.memory_percent = Gauge(
            "server_memory_usage_percent",
            "Simulated server memory utilization percentage (0-100).",
            ["host", "env"],
            registry=registry,
        )
        self.http_errors_total = Counter(
            "server_http_errors_total",
            "Cumulative simulated HTTP 5xx errors per host.",
            ["host", "env"],
            registry=registry,
        )
        self.pinned_cpu: dict[str, float] = {}
        self.pinned_memory: dict[str, float] = {}
        self.reset()

    def set_metrics(
        self,
        host: str,
        cpu: float,
        memory: float | None = None,
        errors: int = 0,
    ) -> dict[str, object]:
        if host not in HOSTS:
            raise ValueError(f"Unknown host {host!r}. Choose from: {HOSTS}")
        if cpu < 0.0 or cpu > 100.0:
            raise ValueError("cpu must be between 0 and 100")
        if memory is not None and (memory < 0.0 or memory > 100.0):
            raise ValueError("memory must be between 0 and 100")
        if errors < 0 or errors > 1000:
            raise ValueError("errors must be between 0 and 1000")

        self.pinned_cpu[host] = round(cpu, 2)
        self.cpu_percent.labels(host=host, env=ENV).set(self.pinned_cpu[host])

        if memory is not None:
            self.pinned_memory[host] = round(memory, 2)
            self.memory_percent.labels(host=host, env=ENV).set(self.pinned_memory[host])

        if errors > 0:
            self.http_errors_total.labels(host=host, env=ENV).inc(errors)

        current_mem = self.registry.get_sample_value(
            "server_memory_usage_percent", {"host": host, "env": ENV}
        )
        return {
            "host": host,
            "env": ENV,
            "cpu_percent": self.pinned_cpu[host],
            "memory_percent": BASELINE_MEMORY[host] if current_mem is None else float(current_mem),
            "errors_added": errors,
        }

    def reset(self) -> dict[str, dict[str, float]]:
        self.pinned_cpu.clear()
        self.pinned_memory.clear()
        snapshot: dict[str, dict[str, float]] = {}
        for host in HOSTS:
            self.cpu_percent.labels(host=host, env=ENV).set(BASELINE_CPU[host])
            self.memory_percent.labels(host=host, env=ENV).set(BASELINE_MEMORY[host])
            # Initialize counter series at 0 so the first Prometheus scrape establishes a baseline.
            self.http_errors_total.labels(host=host, env=ENV).inc(0)
            snapshot[host] = {
                "cpu_percent": BASELINE_CPU[host],
                "memory_percent": BASELINE_MEMORY[host],
            }
        return snapshot

    def tick(self) -> None:
        for host in HOSTS:
            if host in self.pinned_cpu:
                self.cpu_percent.labels(host=host, env=ENV).set(self.pinned_cpu[host])
            else:
                val = round(
                    min(100.0, max(0.0, BASELINE_CPU[host] + random.uniform(-2.0, 2.0))),
                    2,
                )
                self.cpu_percent.labels(host=host, env=ENV).set(val)

            if host in self.pinned_memory:
                self.memory_percent.labels(host=host, env=ENV).set(self.pinned_memory[host])
            else:
                val = round(
                    min(100.0, max(0.0, BASELINE_MEMORY[host] + random.uniform(-1.5, 1.5))),
                    2,
                )
                self.memory_percent.labels(host=host, env=ENV).set(val)

    def current_state(self) -> dict[str, dict[str, object]]:
        out: dict[str, dict[str, object]] = {}
        for host in HOSTS:
            labels = {"host": host, "env": ENV}
            cpu = self.registry.get_sample_value("server_cpu_usage_percent", labels)
            mem = self.registry.get_sample_value("server_memory_usage_percent", labels)
            errs = self.registry.get_sample_value("server_http_errors_total", labels)
            out[host] = {
                "cpu_percent": 0.0 if cpu is None else float(cpu),
                "memory_percent": 0.0 if mem is None else float(mem),
                "http_errors_total": 0.0 if errs is None else float(errs),
                "pinned": host in self.pinned_cpu or host in self.pinned_memory,
            }
        return out


metrics = ServerMetrics()


async def _background_loop() -> None:
    while True:
        metrics.tick()
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task: asyncio.Task[None] | None = None
    if SIMULATE_BACKGROUND:
        task = asyncio.create_task(_background_loop())
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="Bonus Lab 1 Server Simulator",
    description="Two-host CPU/memory/error simulator for learning Grafana Alerting 101 in the UI.",
    lifespan=lifespan,
)


class SimulateRequest(BaseModel):
    host: Literal["web-01", "db-01"] = "web-01"
    cpu: float = Field(default=92.0, ge=0.0, le=100.0)
    memory: float | None = Field(default=None, ge=0.0, le=100.0)
    errors: int = Field(default=0, ge=0, le=1000)


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "hosts": metrics.current_state()}


@app.get("/metrics")
def prometheus_metrics() -> Response:
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)


@app.post("/simulate")
def simulate(req: SimulateRequest) -> dict[str, object]:
    result = metrics.set_metrics(
        host=req.host,
        cpu=req.cpu,
        memory=req.memory,
        errors=req.errors,
    )
    return {"status": "pinned", **result}


@app.post("/reset")
def reset() -> dict[str, object]:
    snapshot = metrics.reset()
    return {"status": "reset", "hosts": snapshot}
