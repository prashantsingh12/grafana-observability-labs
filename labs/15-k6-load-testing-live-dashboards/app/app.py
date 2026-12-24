import asyncio
import random
import time

from fastapi import FastAPI, HTTPException, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

app = FastAPI(title="Lab 15 - Catalog API (k6 Load Test Target)")

REQUEST_COUNT = Counter(
    "catalog_requests_total",
    "Total HTTP requests handled by catalog-api",
    ["route", "status"],
)
IN_FLIGHT = Gauge(
    "catalog_in_flight_requests",
    "Currently executing requests on catalog-api",
)
REQUEST_LATENCY = Histogram(
    "catalog_request_duration_seconds",
    "Server-side request latency in seconds",
    ["route"],
    buckets=[0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 2.0],
)

# Pre-initialize label series so dashboards show clean baselines from scrape #1.
REQUEST_COUNT.labels(route="/items", status="200").inc(0)
REQUEST_COUNT.labels(route="/items", status="503").inc(0)

_active = 0


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "catalog-api"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/items")
async def get_items(item_id: int = Query(default=1, ge=1)) -> dict[str, object]:
    global _active
    start = time.perf_counter()
    _active += 1
    IN_FLIGHT.set(_active)

    try:
        # Base latency: 80-120ms. Beyond 15 concurrent requests, simulate queuing saturation.
        delay_s = random.uniform(0.08, 0.12)
        if _active > 15:
            delay_s += (_active - 15) * 0.025
        await asyncio.sleep(delay_s)

        # Beyond 30 concurrent requests, shed 15% of traffic with HTTP 503.
        if _active > 30 and random.random() < 0.15:
            REQUEST_COUNT.labels(route="/items", status="503").inc()
            REQUEST_LATENCY.labels(route="/items").observe(time.perf_counter() - start)
            raise HTTPException(status_code=503, detail="server saturated — try again")

        REQUEST_COUNT.labels(route="/items", status="200").inc()
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        REQUEST_LATENCY.labels(route="/items").observe(duration_ms / 1000)
        return {"item_id": item_id, "in_flight": _active, "latency_ms": duration_ms}
    finally:
        _active -= 1
        IN_FLIGHT.set(_active)
