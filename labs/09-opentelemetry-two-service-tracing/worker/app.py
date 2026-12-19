import os
import random
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "inventory-worker")
APP_ENV = os.getenv("APP_ENV", "local")
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://tempo:4318").rstrip("/")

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

@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    tracer_provider.shutdown()


app = FastAPI(title="Lab 09 - Inventory Worker", lifespan=lifespan)
# Automatically extracts incoming W3C traceparent headers from requests.
FastAPIInstrumentor.instrument_app(app)


class ReserveRequest(BaseModel):
    order_id: str
    slow: bool = False
    fail: bool = False


def _current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return ""


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.post("/reserve")
def reserve_item(payload: ReserveRequest, request: Request) -> dict:
    trace_id = _current_trace_id()

    with tracer.start_as_current_span("check_stock") as span:
        span.set_attribute("order.id", payload.order_id)
        span.set_attribute("inventory.warehouse", "wh-01")
        span.set_attribute("inventory.in_stock", True)
        time.sleep(random.uniform(0.020, 0.040))

    with tracer.start_as_current_span("reserve_inventory") as span:
        span.set_attribute("order.id", payload.order_id)
        if payload.slow:
            wait_seconds = random.uniform(0.65, 0.85)
            span.set_attribute("inventory.slow_mode", True)
            span.set_attribute("inventory.lock_wait_ms", round(wait_seconds * 1000, 1))
            time.sleep(wait_seconds)
        else:
            span.set_attribute("inventory.slow_mode", False)
            time.sleep(random.uniform(0.025, 0.055))

        if payload.fail:
            try:
                raise RuntimeError("inventory lock timeout")
            except RuntimeError as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, "inventory lock timeout"))
                raise HTTPException(
                    status_code=503,
                    detail={"error": "inventory lock timeout", "trace_id": trace_id},
                ) from exc

    return {
        "reserved": True,
        "order_id": payload.order_id,
        "trace_id": trace_id,
        "received_traceparent": request.headers.get("traceparent", ""),
    }
