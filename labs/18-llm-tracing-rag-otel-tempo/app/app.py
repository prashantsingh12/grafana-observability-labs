import asyncio
from contextlib import asynccontextmanager
import logging
import os
import random
import re
import time
import uuid

from fastapi import FastAPI, HTTPException
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel

VALID_SCENARIOS = ("normal", "slow_retrieval", "slow_tool", "tool_error")
SIMULATE_BACKGROUND = os.getenv("SIMULATE_BACKGROUND", "true").strip().lower() == "true"
# Privacy-first default: record metadata only (never raw prompt/reply text) on trace spans.
CAPTURE_CONTENT = os.getenv("CAPTURE_CONTENT", "false").strip().lower() == "true"
# Use custom flag (not OTel's OTEL_SDK_DISABLED) so InMemorySpanExporter unit tests stay active.
DISABLE_OTLP_EXPORT = os.getenv("DISABLE_OTLP_EXPORT", "false").strip().lower() == "true"
logger = logging.getLogger("rag-agent-api")


class UpstreamTimeoutError(RuntimeError):
    """Simulated external API timeout during an agent tool call."""


def _build_traces_endpoint(raw_endpoint: str) -> str:
    endpoint = raw_endpoint.strip().rstrip("/")
    if endpoint.endswith("/v1/traces"):
        return endpoint
    return f"{endpoint}/v1/traces"


def _extract_order_id(question: str) -> str:
    match = re.search(r"#?(ORD-\d+)", question, re.IGNORECASE)
    return match.group(1).upper() if match else "ORD-4821"


def _configure_tracing() -> TracerProvider | None:
    if DISABLE_OTLP_EXPORT:
        return None
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", "rag-agent-api"),
            "deployment.environment.name": os.getenv("APP_ENV", "local"),
        }
    )
    provider = TracerProvider(resource=resource)
    endpoint = _build_traces_endpoint(
        os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4318")
    )
    exporter = OTLPSpanExporter(endpoint=endpoint)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return provider


_tracer_provider = _configure_tracing()


def _estimate_tokens(text: str) -> int:
    return max(len(text.split()) * 2, 12)


async def run_agent_workflow(
    question: str,
    scenario: str = "normal",
    tracer: trace.Tracer | None = None,
    sleep_scale: float = 1.0,
) -> dict[str, object]:
    """Run a simulated RAG + tool-calling agent aligned with selected OTel GenAI conventions.

    All AI operations are simulated locally (using SpanKind.INTERNAL by default rather than
    CLIENT for external APIs), and tool retries emit simplified per-attempt sibling spans.
    Uses current `gen_ai.provider.name` (replacing legacy `gen_ai.system`).
    """
    if scenario not in VALID_SCENARIOS:
        raise ValueError(f"Unknown scenario {scenario!r}. Choose from: {VALID_SCENARIOS}")

    active_tracer = tracer or trace.get_tracer("rag-agent-api")
    start = time.perf_counter()
    order_id = _extract_order_id(question)

    # Parent span wrapping the entire agent workflow.
    with active_tracer.start_as_current_span("invoke_agent support-rag-agent") as root:
        trace_id = format(root.get_span_context().trace_id, "032x")
        root.set_attribute("gen_ai.operation.name", "invoke_agent")
        root.set_attribute("gen_ai.agent.name", "support-rag-agent")
        root.set_attribute("rag.scenario", scenario)
        root.set_attribute("prompt.char_count", len(question))
        if CAPTURE_CONTENT:
            # Opt-in local debugging only. Custom preview attr (official OTel opt-in attr is
            # `gen_ai.input.messages`). Truncating text is NOT redaction or anonymization.
            root.set_attribute("rag.input.preview", question[:120])

        # 1. Embed the user's question into a numeric vector.
        with active_tracer.start_as_current_span("embeddings text-embedding-3-small") as emb:
            emb.set_attribute("gen_ai.operation.name", "embeddings")
            # "simulator" is a custom synthetic provider name for this key-free lab.
            emb.set_attribute("gen_ai.provider.name", "simulator")
            emb.set_attribute("gen_ai.request.model", "text-embedding-3-small")
            emb_tokens = _estimate_tokens(question)
            emb.set_attribute("gen_ai.usage.input_tokens", emb_tokens)
            await asyncio.sleep(random.uniform(0.04, 0.08) * sleep_scale)

        # 2. Vector similarity search against the policy knowledge base.
        with active_tracer.start_as_current_span("retrieval policy-vector-store") as ret:
            ret.set_attribute("gen_ai.operation.name", "retrieval")
            ret.set_attribute("gen_ai.data_source.id", "policy-vector-store")
            ret.set_attribute("db.system.name", "in_memory_vector")
            ret.set_attribute("gen_ai.retrieval.top_k", 3)
            ret.set_attribute("rag.chunks_returned", 3)
            ret.set_attribute("rag.doc_ids", ["policy-returns", "shipping-sla", "faq-refunds"])
            ret_delay = (
                random.uniform(0.55, 0.70)
                if scenario == "slow_retrieval"
                else random.uniform(0.05, 0.11)
            )
            await asyncio.sleep(ret_delay * sleep_scale)

        # 3. External tool call (simplified per-attempt spans for learning; production
        #    conventions often wrap automatic retries under one logical execute_tool span).
        tool_attempts = 2 if scenario == "tool_error" else 1
        tool_status = "delivered"
        for attempt in range(1, tool_attempts + 1):
            with active_tracer.start_as_current_span("execute_tool lookup_order_status") as tool:
                tool.set_attribute("gen_ai.operation.name", "execute_tool")
                tool.set_attribute("gen_ai.tool.name", "lookup_order_status")
                tool.set_attribute("gen_ai.tool.call.id", f"call_{uuid.uuid4().hex[:8]}")
                tool.set_attribute("tool.retry_attempt", attempt)

                if scenario == "tool_error" and attempt == 1:
                    await asyncio.sleep(random.uniform(0.22, 0.30) * sleep_scale)
                    exc = UpstreamTimeoutError("order-service timed out after 250ms")
                    tool.record_exception(exc)
                    tool.set_status(Status(StatusCode.ERROR, str(exc)))
                    tool.set_attribute("error.type", "UpstreamTimeoutError")
                    continue

                tool_delay = (
                    random.uniform(0.60, 0.78)
                    if scenario == "slow_tool"
                    else random.uniform(0.06, 0.12)
                )
                await asyncio.sleep(tool_delay * sleep_scale)
                tool.set_attribute("tool.result.status", tool_status)

        # 4. Final LLM call combining retrieved docs + tool output into an answer.
        in_tokens = emb_tokens + 420
        out_tokens = random.randint(90, 180)
        with active_tracer.start_as_current_span("chat gpt-4o-mini") as llm:
            llm.set_attribute("gen_ai.operation.name", "chat")
            # "simulator" is a custom synthetic provider name for this key-free lab.
            llm.set_attribute("gen_ai.provider.name", "simulator")
            llm.set_attribute("gen_ai.request.model", "gpt-4o-mini")
            llm.set_attribute("gen_ai.response.model", "gpt-4o-mini")
            llm.set_attribute("gen_ai.usage.input_tokens", in_tokens)
            llm.set_attribute("gen_ai.usage.output_tokens", out_tokens)
            llm.set_attribute("gen_ai.response.finish_reasons", ["stop"])
            await asyncio.sleep(random.uniform(0.18, 0.30) * sleep_scale)

        total_ms = round((time.perf_counter() - start) * 1000, 1)
        root.set_attribute("rag.total_ms", total_ms)
        reply = (
            f"[Simulated {scenario}] Order #{order_id} status is '{tool_status}'. "
            "Returns are accepted within 30 days (policy-returns)."
        )
        return {
            "trace_id": trace_id,
            "scenario": scenario,
            "tool_attempts": tool_attempts,
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "total_ms": total_ms,
            "reply": reply,
        }


async def _background_loop() -> None:
    scenarios = ("normal", "normal", "slow_retrieval", "slow_tool", "tool_error")
    idx = 0
    while True:
        scenario = scenarios[idx % len(scenarios)]
        idx += 1
        try:
            await run_agent_workflow(
                "Where is my order #ORD-4821, and what is your return policy?",
                scenario=scenario,
            )
        except Exception:
            logger.exception("Background RAG trace simulation failed")
        await asyncio.sleep(6.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_background_loop()) if SIMULATE_BACKGROUND else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        # Flush buffered spans cleanly on shutdown so BatchSpanProcessor does not drop them.
        if _tracer_provider is not None:
            _tracer_provider.shutdown()


app = FastAPI(title="Lab 18 - RAG & Agent Tracing (OTel + Tempo)", lifespan=lifespan)
if not DISABLE_OTLP_EXPORT:
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app)


class AskRequest(BaseModel):
    question: str = "Where is my order #ORD-4821, and what is your return policy?"
    scenario: str = "normal"


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "rag-agent-api",
        "capture_content": CAPTURE_CONTENT,
        "simulate_background": SIMULATE_BACKGROUND,
    }


@app.post("/ask")
async def ask(req: AskRequest) -> dict[str, object]:
    if req.scenario not in VALID_SCENARIOS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scenario {req.scenario!r}. Choose from: {VALID_SCENARIOS}",
        )
    return await run_agent_workflow(req.question, scenario=req.scenario)
