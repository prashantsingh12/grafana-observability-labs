# Lab 18: Tracing RAG & Agents in Grafana Tempo with OpenTelemetry

Trace every step of a **simulated RAG + tool-calling AI agent** (`invoke_agent` -> `embeddings` -> `retrieval` -> `execute_tool` -> `chat`) with **zero paid API keys and zero model downloads**. The AI/RAG operations are simulated with realistic delays, predefined policy docs, and synthetic token estimates, while the **OpenTelemetry traces, Grafana Alloy pipeline, Tempo storage, and Grafana visualizations are 100% real**.

Spans are aligned with **selected OpenTelemetry GenAI semantic conventions** (`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.data_source.id`, `gen_ai.retrieval.top_k`, `gen_ai.usage.*`). Because everything runs locally in one simulator, manual spans default to `SpanKind.INTERNAL` (in production, external LLM/vector API calls typically use `SpanKind.CLIENT`).

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` in production. Spans capture **metadata only** by default (`CAPTURE_CONTENT=false`).

## Key Terms (Plain English)

- **LLM:** An AI model that understands and generates text.
- **RAG (Retrieval-Augmented Generation):** Looking up relevant company documents *before* asking the LLM to answer, helping reduce hallucinations.
- **Embeddings & Vector Search:** Converting text into numbers (*embeddings*) so a vector store can find similar meanings (*vector retrieval*).
- **AI Agent & Tool Calling:** An AI workflow that calls external APIs/databases (like `lookup_order_status`) to fetch live facts before answering.
- **Trace, Span & Waterfall:** A **trace** is one request's full journey; each step inside it is a **span**; the **waterfall** timeline shows start/end times and bottlenecks.
- **OpenTelemetry (OTel) & OTLP:** The open standard for telemetry and the protocol that transports traces between components.
- **Alloy, Tempo & TraceQL:** **Alloy** collects/processes traces, **Tempo** stores/searches them, and **TraceQL** queries specific slow, failed, or retried spans.
- **PII & Opt-in:** Personally identifiable information (names, emails, IDs) kept off spans unless capture is explicitly enabled (*opt-in*).

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (optional, for running `traffic.py`)
- Free local ports: `3000`, `3200`, `4317`, `4318`, `8000`, `12345` *(stop earlier labs first if any port is already in use)*

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/18-llm-tracing-rag-otel-tempo
docker compose up --build
```

Verify readiness in a second terminal before generating load:

```bash
docker compose ps
```

| Service | Readiness URL |
| --- | --- |
| Agent API health | `http://127.0.0.1:8000/health` |
| Tempo readiness | `http://127.0.0.1:3200/ready` |
| Alloy live graph | `http://127.0.0.1:12345` |
| Grafana UI | `http://127.0.0.1:3000` |

Background traffic emits a trace every ~6 seconds automatically. In the second terminal, trigger a mixed burst of all 4 scenarios (on Windows, use `py` if `python` is unavailable):

```bash
python traffic.py --count 12 --mode mixed
```

*(Note: Background traces start at root span `invoke_agent support-rag-agent` with 5 application spans. Requests via `traffic.py` go through FastAPI auto-instrumentation, so their root span is `POST /ask` with `invoke_agent` directly underneath and extra HTTP spans.)*

Run the OpenTelemetry unit tests inside the container:

```bash
docker compose exec app python -m unittest -v test_tracing.py
```

## Verify in Grafana

Open **`http://127.0.0.1:3000/d/lab18-rag-agent-tracing`** (allow a few seconds for Alloy batching + dashboard refresh). The trace tables show full-trace duration—click any **Trace ID** to open its span waterfall and inspect the exact slow, failed, or retried step.

## Teardown

Stop containers while keeping stored traces in the Tempo volume:

```bash
docker compose down
```

Stop containers **and delete** the named Tempo volume (removes stored traces):

```bash
docker compose down -v
```
