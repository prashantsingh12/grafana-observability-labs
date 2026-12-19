import asyncio
import os
import random
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Query
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "orders-gateway")
APP_ENV = os.getenv("APP_ENV", "local")
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://tempo:4318").rstrip("/")
WORKER_URL = os.getenv("WORKER_URL", "http://worker:8001").rstrip("/")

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

# Automatically injects W3C traceparent headers on outgoing httpx calls.
HTTPXClientInstrumentor().instrument()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    tracer_provider.shutdown()


app = FastAPI(title="Lab 09 - Orders Gateway", lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


def _current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return ""


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/orders/{order_id}")
async def get_order(
    order_id: str,
    slow: bool = Query(default=False),
    fail: bool = Query(default=False),
    region: str = Query(default="us-east-1"),
) -> dict:
    with tracer.start_as_current_span("validate_order") as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("order.region", region)
        span.set_attribute("order.slow_mode", slow)
        await asyncio.sleep(random.uniform(0.015, 0.035))

    trace_id = _current_trace_id()
    async with httpx.AsyncClient(timeout=5.0) as client:
        response = await client.post(
            f"{WORKER_URL}/reserve",
            json={"order_id": order_id, "slow": slow, "fail": fail},
        )

    if response.status_code >= 500:
        detail = {
            "error": "downstream inventory worker failed",
            "order_id": order_id,
            "trace_id": trace_id,
            "worker_status": response.status_code,
        }
        current_span = trace.get_current_span()
        current_span.set_status(
            Status(StatusCode.ERROR, f"worker returned {response.status_code}")
        )
        raise HTTPException(status_code=502, detail=detail)

    response.raise_for_status()
    return {
        "order_id": order_id,
        "status": "confirmed",
        "trace_id": trace_id,
        "worker_response": response.json(),
    }
