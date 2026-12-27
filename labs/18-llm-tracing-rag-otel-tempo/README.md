# Lab 18: Tracing RAG & Agents in Grafana Tempo with OpenTelemetry

Trace every step of a **RAG + tool-calling AI agent** (`invoke_agent` -> `embeddings` -> `retrieval` -> `execute_tool` -> `chat`) with **zero paid API keys and zero model downloads**. Spans follow current **OpenTelemetry GenAI semantic conventions** (`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.usage.*`) and flow through **Grafana Alloy** (`memory_limiter` + `batch`) into **Grafana Tempo**.

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` in production. Spans capture **metadata only** by default (`CAPTURE_CONTENT=false`).

## Key Terms (Plain English)

- **RAG (Retrieval-Augmented Generation):** Looking up relevant company documents *before* asking the LLM to answer, so replies stay grounded and up to date.
- **Embeddings & Vector Search:** Converting a question into numbers (*embeddings*) to quickly find matching passages (*vector retrieval*).
- **AI Agent & Tool Call:** An AI workflow that calls external APIs/databases (like `lookup_order_status`) to fetch live facts before answering.
- **Span Waterfall (Trace):** A timeline showing every step inside one user question, including which step was slow, failed, or retried.
- **OpenTelemetry GenAI Conventions:** Shared span attribute names (`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.usage.input_tokens`) so dashboards work across providers.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (optional, for running `traffic.py`)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/18-llm-tracing-rag-otel-tempo
docker compose up --build
```

Background traffic emits a trace every ~6 seconds automatically. In a second terminal, generate a mixed burst of all 4 scenarios:

```bash
python traffic.py --count 12 --mode mixed
```

Run the OpenTelemetry unit tests inside the container:

```bash
docker compose exec app python -m unittest -v test_tracing.py
```

## Verify in Grafana & Alloy

- **RAG & Agent Tracing Dashboard:** `http://127.0.0.1:3000/d/lab18-rag-agent-tracing`
- **Alloy Live Component Graph:** `http://127.0.0.1:12345`
- **Agent API Health:** `http://127.0.0.1:8000/health`

Click any **Trace ID** in the 4 TraceQL panels to open its full span waterfall.

## Teardown

```bash
docker compose down -v
```
