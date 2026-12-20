import asyncio
import json
import os
import random
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode
from prometheus_client import Counter, Histogram
from prometheus_client.openmetrics.exposition import CONTENT_TYPE_LATEST, generate_latest

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "payments-api")
APP_ENV = os.getenv("APP_ENV", "local")
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://tempo:4318").rstrip("/")
LOG_FILE = Path(os.getenv("LOG_FILE", "/var/log/payments-api/app.log"))
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

resource = Resource.create(
    {
        "service.name": SERVICE_NAME,
        "deployment.environment": APP_ENV,
    }
)
tracer_provider = TracerProvider(resource=resource)
tracer_provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{OTLP_ENDPOINT}/v1/traces"))
)
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer(__name__)

REQUEST_COUNT = Counter(
    "payments_requests_total",
    "Total HTTP requests handled by payments-api",
    ["method", "route", "status"],
)
REQUEST_LATENCY = Histogram(
    "payments_request_duration_seconds",
    "Request latency in seconds with OpenMetrics trace exemplars",
    ["route"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5],
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    tracer_provider.shutdown()


app = FastAPI(title="Lab 11 - Payments API (Full LGTM + Exemplars)", lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


def _trace_ids() -> tuple[str, str]:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")
    return "", ""


def _write_log(
    level: str,
    message: str,
    order_id: str,
    status: int,
    latency_ms: float,
    trace_id: str,
    span_id: str,
) -> None:
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "service": SERVICE_NAME,
        "env": APP_ENV,
        "trace_id": trace_id,
        "span_id": span_id,
        "order_id": order_id,
        "status": status,
        "latency_ms": round(latency_ms, 1),
        "message": message,
    }
    line = json.dumps(record)
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/metrics")
def metrics() -> Response:
    # OpenMetrics 1.0 format is required for Prometheus to scrape exemplar trace_ids.
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/charge/{order_id}")
async def charge_order(
    order_id: str,
    slow: bool = Query(default=False),
    fail: bool = Query(default=False),
) -> dict:
    start = time.perf_counter()
    trace_id, span_id = _trace_ids()

    with tracer.start_as_current_span("fraud_check") as span:
        span.set_attribute("order.id", order_id)
        await asyncio.sleep(random.uniform(0.015, 0.035))

    with tracer.start_as_current_span("charge_card") as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("payment.slow_mode", slow)
        if slow:
            await asyncio.sleep(random.uniform(0.60, 0.85))
        else:
            await asyncio.sleep(random.uniform(0.025, 0.060))

        if fail:
            try:
                raise RuntimeError("payment gateway timeout")
            except RuntimeError as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, "payment gateway timeout"))
                duration_s = time.perf_counter() - start
                latency_ms = duration_s * 1000
                exemplar = {"trace_id": trace_id} if trace_id else None
                REQUEST_LATENCY.labels(route="/charge").observe(duration_s, exemplar=exemplar)
                REQUEST_COUNT.labels(method="GET", route="/charge", status="502").inc()
                _write_log(
                    level="ERROR",
                    message="payment gateway timeout",
                    order_id=order_id,
                    status=502,
                    latency_ms=latency_ms,
                    trace_id=trace_id,
                    span_id=span_id,
                )
                raise HTTPException(
                    status_code=502,
                    detail={"error": "payment gateway timeout", "trace_id": trace_id},
                ) from exc

    duration_s = time.perf_counter() - start
    latency_ms = duration_s * 1000
    exemplar = {"trace_id": trace_id} if trace_id else None
    REQUEST_LATENCY.labels(route="/charge").observe(duration_s, exemplar=exemplar)
    REQUEST_COUNT.labels(method="GET", route="/charge", status="200").inc()
    _write_log(
        level="INFO",
        message="charge completed",
        order_id=order_id,
        status=200,
        latency_ms=latency_ms,
        trace_id=trace_id,
        span_id=span_id,
    )
    return {
        "order_id": order_id,
        "status": "charged",
        "latency_ms": round(latency_ms, 1),
        "trace_id": trace_id,
        "span_id": span_id,
    }
