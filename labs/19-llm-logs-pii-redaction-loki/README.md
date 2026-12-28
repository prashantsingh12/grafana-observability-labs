# Lab 19: LLM Logs, Error Tracking & PII Redaction in Grafana Loki

Track LLM errors (`429` rate limits, truncated `HTTP 200` replies, guardrail blocks) and prove **defense-in-depth PII redaction** with **zero paid API keys and zero model downloads**. Model responses are **simulated**, while **structured JSON logging, Grafana Alloy `stage.replace` scrubbing, Loki TSDB storage, and LogQL analytics are 100% real**.

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and enforce authenticated/TLS access in production.

## Key Terms (Plain English)

- **Structured JSON Logging:** Writing one machine-readable JSON object per log line so dashboards can filter exact fields (`http_status`, `finish_reason`) reliably.
- **HTTP `429` (Rate Limit):** The AI provider temporarily rejected a request because your token or request quota ran out.
- **Truncated Response (`finish_reason: "length"`):** The AI stopped mid-sentence after hitting `max_tokens`, even though HTTP still returned `200 OK`.
- **Guardrail Block:** A safety check blocking unsafe prompts (like prompt-injection attempts) before reaching the LLM.
- **PII (Personally Identifiable Information):** Sensitive customer data such as emails, phone numbers, SSNs, or API keys that must **never** sit raw in log storage.
- **Defense-in-Depth Redaction:** Masking PII in **two independent places**—Layer 1 in your app logger (`[APP_REDACTED_*]`) and Layer 2 in Grafana Alloy (`[ALLOY_REDACTED_*]`) before logs enter Loki.
- **Structured Metadata vs Index Labels:** Loki keeps stream index labels **low-cardinality** (`service`, `env`, `level`, `event`, `model`) and stores high-cardinality IDs like `request_id` safely as structured metadata.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (optional, for running `traffic.py` and host tests)
- Free local ports: `3000`, `3100`, `8000`, `12345` *(stop earlier labs first if any port is busy)*

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/19-llm-logs-pii-redaction-loki
docker compose up --build
```

In a **second terminal**, verify readiness before generating extra traffic:

```bash
docker compose ps
```

| Service | Readiness URL |
| --- | --- |
| LLM gateway health | `http://127.0.0.1:8000/health` |
| Loki readiness | `http://127.0.0.1:3100/ready` |
| Alloy live graph | `http://127.0.0.1:12345` |
| Grafana UI | `http://127.0.0.1:3000` |

Background traffic writes logs every ~4 seconds automatically. Trigger a mixed burst of all 5 scenarios (including synthetic PII; use `py` on Windows if `python` is unavailable):

```bash
python traffic.py --count 15 --mode mixed
```

Run the unit tests inside the container:

```bash
docker compose exec app python -m unittest -v test_redaction.py
```

*(Note: Running `python -m unittest -v test_redaction.py` on the host inside `app/` also runs the 4th test verifying `config.alloy`'s RE2 `stage.replace` capture groups directly!)*

## Verify in Grafana & LogQL

Open **`http://127.0.0.1:3000/d/lab19-llm-logs-pii`** and confirm:
- **Raw PII Leaked** stays **`0`** (green).
- **App Redacted** (`[APP_REDACTED_*]`) and **Alloy Redacted** (`[ALLOY_REDACTED_*]`) both show counts > 0.
- Panel 5 shows `429` rate limits, `finish_reason="length"` truncated replies, and guardrail blocks.

## Teardown

Stop containers while keeping stored logs in the named Loki volume:

```bash
docker compose down
```

Stop containers **and delete** the named Loki volume (removes stored logs):

```bash
docker compose down -v
```
