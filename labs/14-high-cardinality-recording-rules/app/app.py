import asyncio
import random
import time
import uuid

from fastapi import FastAPI, HTTPException, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = FastAPI(title="Lab 14 - Cardinality Demo API")

# Bounded, production-safe metrics (low cardinality).
CLEAN_REQUESTS = Counter(
    "api_requests_clean_total",
    "Bounded HTTP request counter (route + status only)",
    ["route", "status"],
)
REQUEST_LATENCY = Histogram(
    "api_request_duration_seconds",
    "Request latency histogram (bounded by route)",
    ["route"],
    buckets=[0.02, 0.05, 0.1, 0.25, 0.5, 1.0],
)

# Intentionally toxic anti-pattern metric for local demonstration ONLY.
# Capped at MAX_BAD_SERIES so it never OOM-kills a learner's laptop.
BAD_REQUESTS = Counter(
    "api_requests_bad_total",
    "High-cardinality counter anti-pattern (includes user_id and request_id)",
    ["route", "status", "user_id", "request_id"],
)

# Python's Counter exports both _total and _created series, so 4,000 label sets ~= 8,000 samples
# (stays cleanly below Prometheus's per-scrape sample_limit: 10000).
MAX_BAD_SERIES = 4000
_state = {"bad_metrics_enabled": True, "bad_series_created": 0}

# Pre-initialize clean series so queries return real numbers from scrape #1.
CLEAN_REQUESTS.labels(route="/orders", status="200").inc(0)
CLEAN_REQUESTS.labels(route="/orders", status="500").inc(0)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "cardinality-api"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/cardinality")
def get_cardinality() -> dict[str, object]:
    return {
        "bad_metrics_enabled": _state["bad_metrics_enabled"],
        "bad_series_created": _state["bad_series_created"],
        "max_bad_series_cap": MAX_BAD_SERIES,
    }


@app.post("/cardinality")
def set_cardinality(enabled: bool = Query(...)) -> dict[str, object]:
    _state["bad_metrics_enabled"] = enabled
    return get_cardinality()


@app.get("/orders")
async def list_orders() -> dict[str, object]:
    start = time.perf_counter()
    await asyncio.sleep(random.uniform(0.02, 0.08))

    status = "500" if random.random() < 0.02 else "200"
    CLEAN_REQUESTS.labels(route="/orders", status=status).inc()
    REQUEST_LATENCY.labels(route="/orders").observe(time.perf_counter() - start)

    if _state["bad_metrics_enabled"] and _state["bad_series_created"] < MAX_BAD_SERIES:
        user_id = f"user-{random.randint(1, 100000)}"
        request_id = uuid.uuid4().hex[:12]
        BAD_REQUESTS.labels(
            route="/orders",
            status=status,
            user_id=user_id,
            request_id=request_id,
        ).inc()
        _state["bad_series_created"] += 1

    if status == "500":
        raise HTTPException(status_code=500, detail="synthetic order failure")
    return {"status": "ok", "bad_series_created": _state["bad_series_created"]}
