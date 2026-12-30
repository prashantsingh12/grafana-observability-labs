"""Two-host memory/CPU simulator for Bonus Lab 2: Grafana Alerting 102."""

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
    Gauge,
    REGISTRY,
    generate_latest,
)
from pydantic import BaseModel, Field
from starlette.responses import Response

HOSTS: tuple[str, ...] = ("web-mumbai-01", "db-london-01")
ENV = "prod"

BASELINE_MEMORY: dict[str, float] = {
    "web-mumbai-01": 62.0,
    "db-london-01": 58.0,
}
BASELINE_CPU: dict[str, float] = {
    "web-mumbai-01": 28.0,
    "db-london-01": 32.0,
}

SIMULATE_BACKGROUND = os.getenv("SIMULATE_BACKGROUND", "true").strip().lower() == "true"


class HostMetrics:
    """Low-cardinality Prometheus gauges; location/team labels are added by prometheus.yml."""

    def __init__(self, registry: CollectorRegistry = REGISTRY) -> None:
        self.registry = registry
        self.memory_percent = Gauge(
            "server_memory_usage_percent",
            "Simulated server memory utilization percentage (0-100).",
            ["host", "env"],
            registry=registry,
        )
        self.cpu_percent = Gauge(
            "server_cpu_usage_percent",
            "Simulated server CPU utilization percentage (0-100).",
            ["host", "env"],
            registry=registry,
        )
        self.pinned_memory: dict[str, float] = {}
        self.pinned_cpu: dict[str, float] = {}
        self.reset()

    def set_metrics(
        self,
        host: str,
        memory: float,
        cpu: float | None = None,
    ) -> dict[str, object]:
        if host not in HOSTS:
            raise ValueError(f"Unknown host {host!r}. Choose from: {HOSTS}")
        if memory < 0.0 or memory > 100.0:
            raise ValueError("memory must be between 0 and 100")
        if cpu is not None and (cpu < 0.0 or cpu > 100.0):
            raise ValueError("cpu must be between 0 and 100")

        self.pinned_memory[host] = round(memory, 2)
        self.memory_percent.labels(host=host, env=ENV).set(self.pinned_memory[host])

        if cpu is not None:
            self.pinned_cpu[host] = round(cpu, 2)
            self.cpu_percent.labels(host=host, env=ENV).set(self.pinned_cpu[host])

        current_cpu = self.registry.get_sample_value(
            "server_cpu_usage_percent", {"host": host, "env": ENV}
        )
        return {
            "host": host,
            "env": ENV,
            "memory_percent": self.pinned_memory[host],
            "cpu_percent": BASELINE_CPU[host] if current_cpu is None else float(current_cpu),
        }

    def reset(self) -> dict[str, dict[str, float]]:
        self.pinned_memory.clear()
        self.pinned_cpu.clear()
        snapshot: dict[str, dict[str, float]] = {}
        for host in HOSTS:
            self.memory_percent.labels(host=host, env=ENV).set(BASELINE_MEMORY[host])
            self.cpu_percent.labels(host=host, env=ENV).set(BASELINE_CPU[host])
            snapshot[host] = {
                "memory_percent": BASELINE_MEMORY[host],
                "cpu_percent": BASELINE_CPU[host],
            }
        return snapshot

    def tick(self) -> None:
        for host in HOSTS:
            if host in self.pinned_memory:
                self.memory_percent.labels(host=host, env=ENV).set(self.pinned_memory[host])
            else:
                val = round(
                    min(100.0, max(0.0, BASELINE_MEMORY[host] + random.uniform(-1.5, 1.5))),
                    2,
                )
                self.memory_percent.labels(host=host, env=ENV).set(val)

            if host in self.pinned_cpu:
                self.cpu_percent.labels(host=host, env=ENV).set(self.pinned_cpu[host])
            else:
                val = round(
                    min(100.0, max(0.0, BASELINE_CPU[host] + random.uniform(-2.0, 2.0))),
                    2,
                )
                self.cpu_percent.labels(host=host, env=ENV).set(val)

    def current_state(self) -> dict[str, dict[str, object]]:
        out: dict[str, dict[str, object]] = {}
        for host in HOSTS:
            labels = {"host": host, "env": ENV}
            mem = self.registry.get_sample_value("server_memory_usage_percent", labels)
            cpu = self.registry.get_sample_value("server_cpu_usage_percent", labels)
            out[host] = {
                "memory_percent": 0.0 if mem is None else float(mem),
                "cpu_percent": 0.0 if cpu is None else float(cpu),
                "pinned": host in self.pinned_memory or host in self.pinned_cpu,
            }
        return out


metrics = HostMetrics()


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
    title="Bonus Lab 2 Multi-Channel Alerting Simulator",
    description="Two-host simulator (web-mumbai-01, db-london-01) for Grafana Alerting 102.",
    lifespan=lifespan,
)


class SimulateRequest(BaseModel):
    host: Literal["web-mumbai-01", "db-london-01"] = "web-mumbai-01"
    memory: float = Field(default=93.40, ge=0.0, le=100.0)
    cpu: float | None = Field(default=None, ge=0.0, le=100.0)


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "hosts": metrics.current_state()}


@app.get("/metrics")
def prometheus_metrics() -> Response:
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)


@app.post("/simulate")
def simulate(req: SimulateRequest) -> dict[str, object]:
    result = metrics.set_metrics(host=req.host, memory=req.memory, cpu=req.cpu)
    return {"status": "pinned", **result}


@app.post("/reset")
def reset() -> dict[str, object]:
    snapshot = metrics.reset()
    return {"status": "reset", "hosts": snapshot}
