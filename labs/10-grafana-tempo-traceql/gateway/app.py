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

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "store-gateway")
APP_ENV = os.getenv("APP_ENV", "local")
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://tempo:4318").rstrip("/")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8001").rstrip("/")
VALID_MODES = {"fast", "slow", "nplus1"}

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

# Automatically injects W3C traceparent headers on outbound httpx calls.
HTTPXClientInstrumentor().instrument()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    tracer_provider.shutdown()


app = FastAPI(title="Lab 10 - Store Gateway", lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


def _current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return ""


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/storefront")
async def storefront(mode: str = Query(default="fast")) -> dict:
    if mode not in VALID_MODES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid mode '{mode}'. Choose from: fast, slow, nplus1.",
        )

    with tracer.start_as_current_span("render_storefront") as span:
        span.set_attribute("storefront.mode", mode)
        await asyncio.sleep(random.uniform(0.010, 0.025))

    trace_id = _current_trace_id()
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(f"{CATALOG_URL}/products", params={"mode": mode})
        response.raise_for_status()

    return {
        "mode": mode,
        "trace_id": trace_id,
        "catalog_response": response.json(),
    }
