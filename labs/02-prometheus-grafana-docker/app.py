"""Lab 02: FastAPI service instrumented for a 4-panel Grafana Golden Signals dashboard."""

from __future__ import annotations

import random
import time

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

app = FastAPI(title="Lab 02 Orders API", version="1.0.0")

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by route and status code.",
    labelnames=("route", "status"),
)

ORDERS_IN_FLIGHT = Gauge(
    "orders_in_flight",
    "Current number of requests actively being processed.",
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "Latency of HTTP requests in seconds.",
    labelnames=("route",),
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check endpoint."""
    HTTP_REQUESTS_TOTAL.labels(route="/health", status="200").inc()
    return {"status": "ok"}


@app.get("/orders")
def create_order() -> dict[str, object]:
    """Normal fast endpoint (25ms - 180ms)."""
    start = time.perf_counter()
    ORDERS_IN_FLIGHT.inc()
    try:
        delay = random.uniform(0.025, 0.18)
        time.sleep(delay)
        HTTP_REQUESTS_TOTAL.labels(route="/orders", status="200").inc()
        return {"order_id": random.randint(1000, 9999), "status": "confirmed"}
    finally:
        HTTP_REQUEST_DURATION_SECONDS.labels(route="/orders").observe(time.perf_counter() - start)
        ORDERS_IN_FLIGHT.dec()


@app.get("/slow")
def slow_order() -> dict[str, object]:
    """Simulated slow query endpoint (400ms - 1.2s) to visibly move p95 latency."""
    start = time.perf_counter()
    ORDERS_IN_FLIGHT.inc()
    try:
        delay = random.uniform(0.40, 1.20)
        time.sleep(delay)
        HTTP_REQUESTS_TOTAL.labels(route="/slow", status="200").inc()
        return {"status": "slow_ok", "latency_ms": round(delay * 1000, 1)}
    finally:
        HTTP_REQUEST_DURATION_SECONDS.labels(route="/slow").observe(time.perf_counter() - start)
        ORDERS_IN_FLIGHT.dec()


@app.get("/error")
def trigger_error() -> JSONResponse:
    """Deliberately return HTTP 500 so Grafana's Error Rate panel reacts."""
    start = time.perf_counter()
    HTTP_REQUESTS_TOTAL.labels(route="/error", status="500").inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(route="/error").observe(time.perf_counter() - start)
    return JSONResponse(status_code=500, content={"error": "simulated downstream failure"})


@app.get("/metrics")
def metrics() -> Response:
    """Expose Prometheus metrics in text exposition format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
