# Lab 17: LLM Metrics, TTFT & Token Cost Dashboard in Grafana

Monitor **AI applications in Grafana** with **zero paid API keys and zero model downloads**. This lab runs a dual-mode FastAPI LLM gateway (`LLM_MODE=simulator` by default, or optional local `LLM_MODE=ollama`), exports bounded-label **Prometheus metrics**, and provisions an **AI FinOps** Grafana dashboard comparing **TTFT**, **decode speed (tokens/sec)**, **input vs output tokens**, and **estimated USD burn rate**.

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` in production. Token prices in `app/app.py` are **illustrative** for learning—verify against real provider invoices.

## Key Terms (Plain English)

- **Token:** A small chunk of text (~3/4 of an English word) that LLMs read and bill by.
- **Input vs Output Tokens:** Input = your prompt/context sent *to* the model; Output = words generated *back* (output tokens usually cost 3×–6× more).
- **TTFT (Time to First Token):** Seconds the user stares at a blank screen waiting for the very first word.
- **Decode Speed (Tokens/sec):** How fast words stream out *after* TTFT.
- **AI FinOps:** Tracking token usage and estimated dollar burn rate in real time so AI costs never surprise your team.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- *(Optional)* [Ollama](https://ollama.com/) only if you want to try `LLM_MODE=ollama`

## Quickstart (Key-Free Simulator)

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/17-llm-metrics-ttft-cost-grafana
docker compose up --build
```

Allow **30–60 seconds** for initial Prometheus scrapes to fill the dashboard (~1.5 simulated LLM requests/sec across `gpt-4o-mini`, `gemini-2.5-flash`, and `llama-3.1-8b-local`).

Optional interactive test call:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Explain TTFT in one sentence","model":"gemini-2.5-flash"}'
```

## Optional: Use Your Own Local Ollama Model

```bash
LLM_MODE=ollama OLLAMA_MODEL=llama3.2:1b docker compose up --build
```

## Verify in Grafana & Prometheus

- **LLM Metrics & AI FinOps Dashboard:** `http://127.0.0.1:3000/d/lab17-llm-metrics-cost`
- **Prometheus UI:** `http://127.0.0.1:9090`
- **Gateway Health:** `http://127.0.0.1:8000/health`

## Teardown

```bash
docker compose down -v
```
