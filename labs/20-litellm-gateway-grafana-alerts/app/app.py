import asyncio
from contextlib import asynccontextmanager
import logging
import os
import random
from typing import Literal
import uuid

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    REGISTRY,
    generate_latest,
)
from pydantic import BaseModel, Field

TEAMS = ("support-bot", "internal-rag", "code-assistant")
MODELS = ("gpt-4o", "gpt-4o-mini", "claude-3-5-sonnet", "llama-3.1-8b-local")
SCENARIOS = ("normal", "primary_429_fallback", "primary_503_fallback", "budget_spike", "all_failed")

# Synthetic illustrative pricing (USD per 1M tokens) — NOT live vendor billing rates.
MODEL_PRICING_PER_1M: dict[str, dict[str, float]] = {
    "gpt-4o": {"in": 2.50, "out": 10.00},
    "claude-3-5-sonnet": {"in": 3.00, "out": 15.00},
    "gpt-4o-mini": {"in": 0.15, "out": 0.60},
    "llama-3.1-8b-local": {"in": 0.00, "out": 0.00},
}

FALLBACK_MAP: dict[str, str] = {
    "gpt-4o": "claude-3-5-sonnet",
    "claude-3-5-sonnet": "gpt-4o-mini",
    "gpt-4o-mini": "llama-3.1-8b-local",
    "llama-3.1-8b-local": "gpt-4o-mini",
}

SIMULATE_BACKGROUND = os.getenv("SIMULATE_BACKGROUND", "true").strip().lower() == "true"
logger = logging.getLogger("litellm-gateway-sim")


class GatewayMetrics:
    """Low-cardinality LiteLLM-aligned simulator metrics for Lab 20.

    Note: This simulator uses simplified names/labels (`litellm_fallback_events`,
    `litellm_request_total_latency_metric_seconds`, `served_model`, `status`) rather
    than exact drop-in real LiteLLM Proxy schemas. See README.md for the mapping table.
    """

    def __init__(self, registry: CollectorRegistry = REGISTRY) -> None:
        self.registry = registry
        self.requests_total = Counter(
            "litellm_proxy_total_requests_metric",
            "Total AI gateway requests by team, requested model, served model, and status.",
            ["team", "requested_model", "served_model", "status"],
            registry=registry,
        )
        self.spend_total = Counter(
            "litellm_spend_metric",
            "Estimated cumulative LLM spend in USD (synthetic lab pricing).",
            ["team", "served_model"],
            registry=registry,
        )
        self.fallback_events_total = Counter(
            "litellm_fallback_events",
            "Total automatic failover events from a primary model to a backup model.",
            ["team", "requested_model", "fallback_model", "reason"],
            registry=registry,
        )
        self.latency_seconds = Histogram(
            "litellm_request_total_latency_metric_seconds",
            "End-to-end AI gateway request latency in seconds (simulator metric).",
            ["served_model"],
            buckets=(0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0),
            registry=registry,
        )
        self.deployment_state = Gauge(
            "litellm_deployment_state",
            "Model deployment health (0=healthy, 1=partial_outage/fallback, 2=outage).",
            ["model"],
            registry=registry,
        )
        for model in MODELS:
            self.deployment_state.labels(model=model).set(0)
        # Pre-initialize bounded low-cardinality counter series to 0 so fresh-start
        # rate(...[2m]) detects the very first burst after a clean Prometheus scrape.
        for team in TEAMS:
            for model in MODELS:
                self.requests_total.labels(
                    team=team, requested_model=model, served_model=model, status="success"
                ).inc(0)
                self.requests_total.labels(
                    team=team, requested_model=model, served_model="none", status="error"
                ).inc(0)
                self.spend_total.labels(team=team, served_model=model).inc(0)
                fb = FALLBACK_MAP[model]
                self.requests_total.labels(
                    team=team, requested_model=model, served_model=fb, status="success"
                ).inc(0)
                for reason in ("rate_limit_429", "upstream_503"):
                    self.fallback_events_total.labels(
                        team=team, requested_model=model, fallback_model=fb, reason=reason
                    ).inc(0)


metrics = GatewayMetrics()


def calculate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    rates = MODEL_PRICING_PER_1M[model]
    cost = (input_tokens * rates["in"] + output_tokens * rates["out"]) / 1_000_000.0
    return round(cost, 6)


def route_completion(
    team: str,
    model: str,
    prompt: str,
    scenario: str = "normal",
    max_tokens: int = 512,
    gw_metrics: GatewayMetrics | None = None,
) -> dict[str, object]:
    """Simulate OpenAI-compatible AI gateway routing, automatic fallback, and cost tracking.

    Inference, provider failures, and token pricing are simulated locally (no API keys),
    while Prometheus scraping, PromQL burn-rate math, Grafana Unified Alerting, and
    webhook alert delivery are 100% real.

    Note: `/v1/chat/completions` returns HTTP 200 with a JSON summary including
    `simulated_http_status` (200/429/503) so demo traffic scripts stay clean.
    """
    if team not in TEAMS:
        raise ValueError(f"Unknown team {team!r}. Choose from: {TEAMS}")
    if model not in MODELS:
        raise ValueError(f"Unknown model {model!r}. Choose from: {MODELS}")
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario {scenario!r}. Choose from: {SCENARIOS}")
    if max_tokens < 1 or max_tokens > 32768:
        raise ValueError("max_tokens must be between 1 and 32768")

    m = gw_metrics or metrics
    request_id = f"chatcmpl-{uuid.uuid4().hex[:10]}"

    if scenario == "all_failed":
        m.deployment_state.labels(model=model).set(2)
        m.requests_total.labels(
            team=team,
            requested_model=model,
            served_model="none",
            status="error",
        ).inc()
        return {
            "id": request_id,
            "team": team,
            "requested_model": model,
            "served_model": "none",
            "scenario": scenario,
            "status": "error",
            "simulated_http_status": 503,
            "fallback_used": False,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "latency_s": 0.0,
        }

    fallback_used = False
    served_model = model
    simulated_http_status = 200

    if scenario in ("primary_429_fallback", "primary_503_fallback"):
        fallback_used = True
        served_model = FALLBACK_MAP[model]
        reason = "rate_limit_429" if scenario == "primary_429_fallback" else "upstream_503"
        simulated_http_status = 429 if scenario == "primary_429_fallback" else 503
        m.deployment_state.labels(model=model).set(1)
        m.fallback_events_total.labels(
            team=team,
            requested_model=model,
            fallback_model=served_model,
            reason=reason,
        ).inc()
        latency_s = round(random.uniform(0.95, 2.20), 3)
    elif scenario == "budget_spike":
        m.deployment_state.labels(model=model).set(0)
        latency_s = round(random.uniform(1.60, 3.40), 3)
    else:
        m.deployment_state.labels(model=model).set(0)
        latency_s = round(random.uniform(0.28, 0.85), 3)

    if scenario == "budget_spike":
        input_tokens = random.randint(22000, 28000)
        out_upper = min(4800, max_tokens)
        out_lower = min(3500, max(1, int(out_upper * 0.75)))
        output_tokens = random.randint(out_lower, out_upper)
    else:
        base_in = max(len(prompt.split()) * 2, 120)
        input_tokens = base_in + random.randint(80, 420)
        out_upper = min(320, max_tokens)
        out_lower = min(80, out_upper)
        output_tokens = random.randint(out_lower, out_upper)

    cost_usd = calculate_cost_usd(served_model, input_tokens, output_tokens)
    m.requests_total.labels(
        team=team,
        requested_model=model,
        served_model=served_model,
        status="success",
    ).inc()
    m.spend_total.labels(team=team, served_model=served_model).inc(cost_usd)
    m.latency_seconds.labels(served_model=served_model).observe(latency_s)

    return {
        "id": request_id,
        "team": team,
        "requested_model": model,
        "served_model": served_model,
        "scenario": scenario,
        "status": "success",
        "simulated_http_status": simulated_http_status,
        "fallback_used": fallback_used,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "latency_s": latency_s,
    }


async def _background_loop() -> None:
    """Emit gentle baseline traffic below alert thresholds until a burst is triggered."""
    pattern = (
        ("support-bot", "gpt-4o-mini", "normal"),
        ("internal-rag", "gpt-4o-mini", "normal"),
        ("code-assistant", "gpt-4o", "normal"),
        ("support-bot", "gpt-4o-mini", "normal"),
        ("internal-rag", "gpt-4o-mini", "primary_429_fallback"),
        ("support-bot", "llama-3.1-8b-local", "normal"),
        ("code-assistant", "claude-3-5-sonnet", "normal"),
        ("support-bot", "gpt-4o-mini", "normal"),
    )
    idx = 0
    while True:
        team, model, scenario = pattern[idx % len(pattern)]
        idx += 1
        try:
            route_completion(
                team=team,
                model=model,
                prompt="Baseline synthetic gateway prompt for health dashboard.",
                scenario=scenario,
            )
        except Exception:
            logger.exception("Background AI gateway simulation failed")
        await asyncio.sleep(3.0)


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


app = FastAPI(title="Lab 20 - LiteLLM-Compatible AI Gateway Simulator", lifespan=lifespan)


class CompletionRequest(BaseModel):
    team: Literal["support-bot", "internal-rag", "code-assistant"] = "support-bot"
    model: Literal["gpt-4o", "gpt-4o-mini", "claude-3-5-sonnet", "llama-3.1-8b-local"] = "gpt-4o"
    prompt: str = "Summarize this quarter's incident review in three bullet points."
    scenario: Literal[
        "normal",
        "primary_429_fallback",
        "primary_503_fallback",
        "budget_spike",
        "all_failed",
    ] = "normal"
    max_tokens: int = Field(default=512, ge=1, le=32768)


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "litellm-gateway-sim",
        "simulate_background": SIMULATE_BACKGROUND,
    }


@app.get("/metrics")
def prometheus_metrics() -> Response:
    return Response(content=generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/chat/completions")
def chat_completions(req: CompletionRequest) -> dict[str, object]:
    try:
        return route_completion(
            team=req.team,
            model=req.model,
            prompt=req.prompt,
            scenario=req.scenario,
            max_tokens=req.max_tokens,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
