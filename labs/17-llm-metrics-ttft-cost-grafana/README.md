# Lab 17: LLM Metrics, TTFT & Token Cost Dashboard in Grafana

Monitor **AI applications in Grafana** with **zero paid API keys and zero model downloads**. This lab runs a dual-mode FastAPI LLM gateway (`LLM_MODE=simulator` by default, or optional local `LLM_MODE=ollama`), exports bounded-label **Prometheus metrics**, and provisions an **AI FinOps** Grafana dashboard comparing **TTFT**, **decode speed (tokens/sec)**, **input vs output tokens**, and **projected USD burn rate**.

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` in production. Token prices in `app/app.py` are **illustrative** for learning (not live provider quotes)—verify against real provider invoices.

## Key Terms (Plain English)

- **LLM:** An AI model trained to understand and generate text.
- **Token:** A small piece of text (a word, word fragment, or punctuation; `~3/4` of an English word is only a rough estimate).
- **Input vs Output Tokens:** Input = your prompt/context sent *to* the model; Output = tokens generated *back*.
- **TTFT (Time to First Token, includes queueing, model load & `prefill`):** How long the user waits before the first generated token/text chunk arrives.
- **Decode Speed (`decode` phase, tokens/sec):** How fast output tokens are generated after TTFT.
- **AI FinOps:** Managing, forecasting, and optimizing the cost and business value of AI workloads.

*(Bonus metric exported on `/metrics`: `llm_total_duration_seconds` for end-to-end latency comparisons.)*

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- *(Optional)* [Ollama](https://ollama.com/) only if you want to try `LLM_MODE=ollama`

## Quickstart (Key-Free Simulator)

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/17-llm-metrics-ttft-cost-grafana
docker compose up --build
```

Allow **30–60 seconds** for initial Prometheus scrapes to fill the dashboard (~1.5 synthetic LLM calls/sec across `gpt-4o-mini`, `gemini-2.5-flash`, and `llama-3.1-8b-local`).

Optional interactive test call:

```bash
# Bash / macOS / Linux
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Explain TTFT in one sentence","model":"gemini-2.5-flash"}'
```

```powershell
# Windows PowerShell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/chat" `
  -ContentType "application/json" `
  -Body '{"prompt":"Explain TTFT in one sentence","model":"gemini-2.5-flash"}'
```

## Optional: Use Your Own Local Ollama Model

Pull a small model first (background simulation pauses automatically in Ollama mode, and `req.model` is ignored in favor of `OLLAMA_MODEL`; `/chat` measures gateway-to-upstream TTFT and buffers the full reply before returning JSON):

```bash
ollama pull llama3.2:1b
LLM_MODE=ollama OLLAMA_MODEL=llama3.2:1b docker compose up --build
```

```powershell
ollama pull llama3.2:1b
$env:LLM_MODE="ollama"; $env:OLLAMA_MODEL="llama3.2:1b"; docker compose up --build
```

Then send a few `POST /chat` requests to populate the dashboard with real Ollama metrics.

## Verify in Grafana & Prometheus

- **LLM Metrics & AI FinOps Dashboard:** `http://127.0.0.1:3000/d/lab17-llm-metrics-cost`
- **Prometheus UI:** `http://127.0.0.1:9090`
- **Gateway Health:** `http://127.0.0.1:8000/health`

## Teardown

```bash
docker compose down -v
```
