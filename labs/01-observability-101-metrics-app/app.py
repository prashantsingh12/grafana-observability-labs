"""Lab 01: Minimal FastAPI service exposing Prometheus Counter, Gauge, and Histogram metrics."""

from __future__ import annotations

import random
import time

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

app = FastAPI(title="Lab 01 Observability Demo", version="1.0.0")

# 1. Counter: total HTTP requests processed (only goes up; resets on restart)
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by route and status code.",
    labelnames=("route", "status"),
)

# 2. Gauge: number of order requests currently being processed right now
ORDERS_IN_FLIGHT = Gauge(
    "orders_in_flight",
    "Current number of /orders requests actively running.",
)

# 3. Histogram: distribution of /orders latency in seconds
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "Latency of HTTP requests in seconds.",
    labelnames=("route",),
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)


@app.get("/health")
def health() -> dict[str, str]:
    """Simple liveness probe."""
    HTTP_REQUESTS_TOTAL.labels(route="/health", status="200").inc()
    return {"status": "ok"}


@app.get("/orders")
def create_order() -> dict[str, object]:
    """Simulate a real endpoint with variable processing latency."""
    start = time.perf_counter()
    ORDERS_IN_FLIGHT.inc()
    try:
        # Simulate variable DB/downstream latency between 20ms and 350ms
        simulated_delay = random.uniform(0.02, 0.35)
        time.sleep(simulated_delay)
        HTTP_REQUESTS_TOTAL.labels(route="/orders", status="200").inc()
        return {
            "order_id": random.randint(1000, 9999),
            "status": "confirmed",
            "latency_ms": round(simulated_delay * 1000, 1),
        }
    finally:
        elapsed = time.perf_counter() - start
        HTTP_REQUEST_DURATION_SECONDS.labels(route="/orders").observe(elapsed)
        ORDERS_IN_FLIGHT.dec()


@app.get("/error")
def trigger_error() -> JSONResponse:
    """Deliberately return HTTP 500 so error-rate graphs visibly react."""
    HTTP_REQUESTS_TOTAL.labels(route="/error", status="500").inc()
    return JSONResponse(
        status_code=500,
        content={"error": "simulated downstream timeout"},
    )


@app.get("/metrics")
def metrics() -> Response:
    """Expose all Prometheus metrics in standard text exposition format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
