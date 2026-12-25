import asyncio
from contextlib import asynccontextmanager
import random

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

ROUTES = ("/checkout", "/catalog", "/search")

REQUEST_COUNT = Counter(
    "gitops_api_requests_total",
    "Total HTTP requests handled by gitops-api",
    ["route", "status"],
)
REQUEST_LATENCY = Histogram(
    "gitops_api_request_duration_seconds",
    "Server-side request latency in seconds",
    ["route"],
    buckets=[0.05, 0.1, 0.2, 0.35, 0.5, 1.0],
)

# Pre-initialize label series so provisioned dashboards render clean baselines from scrape #1.
for _route in ROUTES:
    REQUEST_COUNT.labels(route=_route, status="200").inc(0)
    REQUEST_COUNT.labels(route=_route, status="500").inc(0)


async def _simulate_traffic() -> None:
    """Local background traffic simulator so GitOps dashboards populate out of the box."""
    while True:
        route = random.choices(ROUTES, weights=[0.25, 0.5, 0.25], k=1)[0]
        if route == "/checkout":
            latency_s = random.uniform(0.14, 0.28)
            status = "500" if random.random() < 0.025 else "200"
        elif route == "/search":
            latency_s = random.uniform(0.09, 0.22)
            status = "500" if random.random() < 0.015 else "200"
        else:
            latency_s = random.uniform(0.06, 0.14)
            status = "500" if random.random() < 0.008 else "200"

        REQUEST_COUNT.labels(route=route, status=status).inc()
        REQUEST_LATENCY.labels(route=route).observe(latency_s)
        # ~5 requests/second total across the three routes.
        await asyncio.sleep(0.2)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_simulate_traffic())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Lab 16 - GitOps Dashboards Target API", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "gitops-api"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
