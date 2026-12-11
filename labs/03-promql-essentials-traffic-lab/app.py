"""Lab 03: Multi-route FastAPI shop service built to practice PromQL rate(), sum by, and p95 latency."""

from __future__ import annotations

import random
import time

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

app = FastAPI(title="Lab 03 Shop API", version="1.0.0")

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests grouped by method, route, and status code.",
    labelnames=("method", "route", "status"),
)

HTTP_REQUESTS_IN_FLIGHT = Gauge(
    "http_requests_in_flight",
    "Current number of active requests per route (instant gauge).",
    labelnames=("route",),
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency distribution in seconds.",
    labelnames=("route",),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)


def _record_request(method: str, route: str, status: str, elapsed: float) -> None:
    HTTP_REQUESTS_TOTAL.labels(method=method, route=route, status=status).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(route=route).observe(elapsed)


@app.get("/health")
def health() -> dict[str, str]:
    """Fast liveness check."""
    start = time.perf_counter()
    _record_request("GET", "/health", "200", time.perf_counter() - start)
    return {"status": "ok"}


@app.get("/catalog")
def list_catalog() -> dict[str, object]:
    """Fast read route (15ms - 60ms) representing high-volume browsing traffic."""
    route = "/catalog"
    start = time.perf_counter()
    HTTP_REQUESTS_IN_FLIGHT.labels(route=route).inc()
    try:
        time.sleep(random.uniform(0.015, 0.060))
        _record_request("GET", route, "200", time.perf_counter() - start)
        return {"items": 24, "page": 1}
    finally:
        HTTP_REQUESTS_IN_FLIGHT.labels(route=route).dec()


@app.post("/cart")
def add_to_cart() -> Response:
    """Medium write route (40ms - 150ms) with occasional 400 validation errors."""
    route = "/cart"
    start = time.perf_counter()
    HTTP_REQUESTS_IN_FLIGHT.labels(route=route).inc()
    try:
        time.sleep(random.uniform(0.040, 0.150))
        if random.random() < 0.05:
            _record_request("POST", route, "400", time.perf_counter() - start)
            return JSONResponse(status_code=400, content={"error": "invalid_quantity"})
        _record_request("POST", route, "200", time.perf_counter() - start)
        return JSONResponse(status_code=200, content={"cart_items": random.randint(1, 5)})
    finally:
        HTTP_REQUESTS_IN_FLIGHT.labels(route=route).dec()


@app.post("/checkout")
def checkout() -> Response:
    """Slower payment route (180ms - 900ms, occasional 1.5s tail) with ~8% 500 errors."""
    route = "/checkout"
    start = time.perf_counter()
    HTTP_REQUESTS_IN_FLIGHT.labels(route=route).inc()
    try:
        delay = random.uniform(0.180, 0.900)
        if random.random() < 0.10:
            delay = random.uniform(1.10, 1.65)
        time.sleep(delay)

        if random.random() < 0.08:
            _record_request("POST", route, "500", time.perf_counter() - start)
            return JSONResponse(status_code=500, content={"error": "payment_gateway_timeout"})

        _record_request("POST", route, "200", time.perf_counter() - start)
        return JSONResponse(
            status_code=200,
            content={"order_id": random.randint(10000, 99999), "status": "paid"},
        )
    finally:
        HTTP_REQUESTS_IN_FLIGHT.labels(route=route).dec()


@app.get("/metrics")
def metrics() -> Response:
    """Expose Prometheus metrics in text exposition format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
