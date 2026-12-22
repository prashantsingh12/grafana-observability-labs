import asyncio
import random
import time

from fastapi import FastAPI, HTTPException, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = FastAPI(title="Lab 13 - Checkout API (99.9% SLO Lab)")

REQUEST_COUNT = Counter(
    "checkout_requests_total",
    "Total HTTP requests handled by checkout-api",
    ["route", "status"],
)
REQUEST_LATENCY = Histogram(
    "checkout_request_duration_seconds",
    "Request latency in seconds",
    ["route"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5],
)

# Pre-initialize label series so status=~"5.." exists from scrape #1 (avoids No Data).
REQUEST_COUNT.labels(route="/checkout", status="200").inc(0)
REQUEST_COUNT.labels(route="/checkout", status="500").inc(0)

_state = {"error_rate": 0.0}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "checkout-api"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/fault")
def get_fault() -> dict[str, float]:
    return {"error_rate": _state["error_rate"]}


@app.post("/fault")
def set_fault(error_rate: float = Query(ge=0.0, le=1.0)) -> dict[str, float]:
    _state["error_rate"] = round(error_rate, 4)
    return {"error_rate": _state["error_rate"]}


@app.get("/checkout")
async def checkout() -> dict[str, object]:
    start = time.perf_counter()
    await asyncio.sleep(random.uniform(0.02, 0.06))

    if random.random() < _state["error_rate"]:
        REQUEST_COUNT.labels(route="/checkout", status="500").inc()
        REQUEST_LATENCY.labels(route="/checkout").observe(time.perf_counter() - start)
        raise HTTPException(status_code=500, detail="synthetic checkout failure")

    REQUEST_COUNT.labels(route="/checkout", status="200").inc()
    duration_ms = round((time.perf_counter() - start) * 1000, 1)
    REQUEST_LATENCY.labels(route="/checkout").observe(duration_ms / 1000)
    return {"status": "ok", "latency_ms": duration_ms}
