import asyncio
from contextlib import asynccontextmanager
import json
import os
import random
import time

from fastapi import FastAPI, HTTPException, Response
import httpx
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel

LLM_MODE = os.getenv("LLM_MODE", "simulator").strip().lower()
SIMULATE_BACKGROUND = os.getenv("SIMULATE_BACKGROUND", "true").strip().lower() == "true"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:1b")

# Illustrative USD prices per 1M tokens for AI FinOps learning (verify against live provider invoices).
# Self-hosted models show $0 API token fees, though GPU/compute infrastructure still costs money.
MODEL_PROFILES: dict[str, dict[str, float]] = {
    "gpt-4o-mini": {
        "in_usd_per_1m": 0.15,
        "out_usd_per_1m": 0.60,
        "ttft_min": 0.30,
        "ttft_max": 0.65,
        "tok_s_min": 65.0,
        "tok_s_max": 85.0,
        "err_prob": 0.012,
    },
    "gemini-2.5-flash": {
        "in_usd_per_1m": 0.15,
        "out_usd_per_1m": 0.60,
        "ttft_min": 0.22,
        "ttft_max": 0.50,
        "tok_s_min": 85.0,
        "tok_s_max": 115.0,
        "err_prob": 0.008,
    },
    "llama-3.1-8b-local": {
        "in_usd_per_1m": 0.00,
        "out_usd_per_1m": 0.00,
        "ttft_min": 0.55,
        "ttft_max": 1.20,
        "tok_s_min": 28.0,
        "tok_s_max": 42.0,
        "err_prob": 0.015,
    },
}

# Strictly bounded labels only (`model`, `direction`, `status`). Never put prompt text or user_id in labels.
LLM_REQUESTS = Counter(
    "llm_requests_total",
    "Total LLM requests handled by the gateway",
    ["model", "status"],
)
LLM_TTFT = Histogram(
    "llm_ttft_seconds",
    "Time to First Token (TTFT) in seconds",
    ["model"],
    buckets=[0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.5, 5.0],
)
LLM_TOTAL_DURATION = Histogram(
    "llm_total_duration_seconds",
    "Total end-to-end LLM response latency in seconds",
    ["model"],
    buckets=[0.5, 1.0, 2.0, 4.0, 8.0, 15.0],
)
LLM_TOKENS = Counter(
    "llm_tokens_total",
    "Total input and output tokens processed",
    ["model", "direction"],
)
LLM_DECODE_DURATION = Counter(
    "llm_decode_duration_seconds_total",
    "Cumulative time spent streaming output tokens after TTFT (for exact weighted tokens/sec)",
    ["model"],
)
LLM_ESTIMATED_COST = Counter(
    "llm_estimated_cost_usd_total",
    "Estimated USD token cost (illustrative pricing)",
    ["model", "direction"],
)

# Pre-initialize label series so dashboards render clean baselines from scrape #1.
for _model in MODEL_PROFILES:
    LLM_REQUESTS.labels(model=_model, status="ok").inc(0)
    LLM_REQUESTS.labels(model=_model, status="error").inc(0)
    LLM_TOKENS.labels(model=_model, direction="input").inc(0)
    LLM_TOKENS.labels(model=_model, direction="output").inc(0)
    LLM_DECODE_DURATION.labels(model=_model).inc(0)
    LLM_ESTIMATED_COST.labels(model=_model, direction="input").inc(0)
    LLM_ESTIMATED_COST.labels(model=_model, direction="output").inc(0)


def _record_success(
    model: str,
    ttft_s: float,
    total_s: float,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, object]:
    profile = MODEL_PROFILES.get(model, MODEL_PROFILES["llama-3.1-8b-local"])
    decode_s = max(total_s - ttft_s, 0.001)
    in_cost = (input_tokens / 1_000_000) * profile["in_usd_per_1m"]
    out_cost = (output_tokens / 1_000_000) * profile["out_usd_per_1m"]

    LLM_REQUESTS.labels(model=model, status="ok").inc()
    LLM_TTFT.labels(model=model).observe(ttft_s)
    LLM_TOTAL_DURATION.labels(model=model).observe(total_s)
    LLM_TOKENS.labels(model=model, direction="input").inc(input_tokens)
    LLM_TOKENS.labels(model=model, direction="output").inc(output_tokens)
    LLM_DECODE_DURATION.labels(model=model).inc(decode_s)
    LLM_ESTIMATED_COST.labels(model=model, direction="input").inc(in_cost)
    LLM_ESTIMATED_COST.labels(model=model, direction="output").inc(out_cost)

    return {
        "model": model,
        "ttft_seconds": round(ttft_s, 3),
        "total_seconds": round(total_s, 3),
        "decode_tokens_per_sec": round(output_tokens / decode_s, 1),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": round(in_cost + out_cost, 6),
    }


async def _simulate_call(model: str, prompt_text: str | None = None) -> dict[str, object]:
    profile = MODEL_PROFILES[model]
    input_tokens = max(len(prompt_text.split()) * 2, 12) if prompt_text else random.randint(150, 900)
    output_tokens = random.randint(80, 320)

    ttft_s = random.uniform(profile["ttft_min"], profile["ttft_max"])
    # Longer prompts slightly increase prefill time (TTFT).
    ttft_s += (input_tokens / 1000) * 0.12
    tok_s = random.uniform(profile["tok_s_min"], profile["tok_s_max"])
    decode_s = output_tokens / tok_s

    if prompt_text is not None:
        # Keep interactive POST /chat snappy while still reflecting realistic delay ratios.
        await asyncio.sleep(min(ttft_s + decode_s * 0.1, 1.5))

    if random.random() < profile["err_prob"]:
        LLM_REQUESTS.labels(model=model, status="error").inc()
        raise RuntimeError(f"Simulated upstream error for {model}")

    result = _record_success(model, ttft_s, ttft_s + decode_s, input_tokens, output_tokens)
    result["mode"] = "simulator"
    result["reply"] = f"[Simulated {model}] Processed ~{input_tokens} input tokens and generated ~{output_tokens} output tokens."
    return result


async def _ollama_call(prompt_text: str, model_name: str) -> dict[str, object]:
    start = time.perf_counter()
    ttft_s: float | None = None
    chunks: list[str] = []
    input_tokens = 0
    output_tokens = 0

    async with httpx.AsyncClient(timeout=60.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/generate",
            json={"model": model_name, "prompt": prompt_text, "stream": True},
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                payload = json.loads(line)
                if ttft_s is None and payload.get("response"):
                    ttft_s = time.perf_counter() - start
                chunks.append(payload.get("response", ""))
                if payload.get("done"):
                    input_tokens = int(payload.get("prompt_eval_count", 0))
                    output_tokens = int(payload.get("eval_count", 0))

    total_s = time.perf_counter() - start
    metric_model = "llama-3.1-8b-local"
    result = _record_success(metric_model, ttft_s or total_s, total_s, input_tokens, output_tokens)
    result["mode"] = "ollama"
    result["ollama_model"] = model_name
    result["reply"] = "".join(chunks)
    return result


async def _background_loop() -> None:
    models = list(MODEL_PROFILES.keys())
    while True:
        model = random.choices(models, weights=[0.4, 0.4, 0.2], k=1)[0]
        try:
            await _simulate_call(model)
        except RuntimeError:
            pass
        # ~1.5 synthetic LLM calls/sec so Grafana graphs populate cleanly within ~30-60s.
        await asyncio.sleep(random.uniform(0.5, 0.85))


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


app = FastAPI(title="Lab 17 - LLM Metrics, TTFT & Cost Gateway", lifespan=lifespan)


class ChatRequest(BaseModel):
    prompt: str
    model: str = "gpt-4o-mini"


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "llm-gateway",
        "mode": LLM_MODE,
        "simulate_background": SIMULATE_BACKGROUND,
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/chat")
async def chat(req: ChatRequest) -> dict[str, object]:
    if LLM_MODE == "ollama":
        try:
            return await _ollama_call(req.prompt, OLLAMA_MODEL)
        except Exception as exc:
            LLM_REQUESTS.labels(model="llama-3.1-8b-local", status="error").inc()
            raise HTTPException(status_code=502, detail=f"Ollama call failed: {exc}") from exc

    if req.model not in MODEL_PROFILES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown model {req.model!r}. Choose from: {list(MODEL_PROFILES.keys())}",
        )
    try:
        return await _simulate_call(req.model, req.prompt)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
