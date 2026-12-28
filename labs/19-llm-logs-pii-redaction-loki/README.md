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

*(Note: Running `python -m unittest -v test_redaction.py` on the host inside `app/` runs all 8 tests—including 2 Python-based regex emulation tests that mirror `config.alloy`'s `stage.replace` capture groups; always validate RE2 against the live Alloy container too.)*

## Verify in Grafana & LogQL

Open **`http://127.0.0.1:3000/d/lab19-llm-logs-pii`** and confirm:
- **Alloy-Redacted Log Lines** > 0 (positive ingestion check proving Layer 2 scrubbing is running).
- **PII Pattern Canary Hits** stays **`0`** (green) using structural RE2 patterns (catches any email, SSN, phone, or `sk-`/`Bearer` key — note zero canary hits is meaningful only when ingestion is healthy, and is not absolute proof of zero PII leakage).
- **App-Redacted Log Lines** (`[APP_REDACTED_*]`) counts Layer 1-masked log lines (not individual tokens inside a line).
- **LLM Failure & Anomaly Rate (per minute)** and **LLM Errors: 429s, Truncated Replies & Guardrails** show simulated upstream `429` rate limits, `finish_reason="length"` truncated replies, and guardrail blocks (note: `/chat` itself returns HTTP `200` with a JSON summary; `http_status` in the logs represents the simulated upstream provider status).

> **Safety & retention note:** Both the Layer 1 and Layer 2 demonstrations in `pii_leak` use a fixed, fictional canary fixture (zero arbitrary caller text—even unmatched passphrases—is written to `app.log`), and logs write only to the file volume tailed by Alloy so `docker compose logs app` stays clean. Never submit real customer PII or live keys. Also note that Loki's 7-day compaction retention (`loki-data`) does **not** purge local `llm-logs` files (`app.log`, `.log.1`).

## Teardown

Stop containers while keeping stored logs (`loki-data`), raw app log files (`llm-logs`), and Alloy file positions (`alloy-data`, preventing duplicate replay on restart):

```bash
docker compose down
```

Stop containers **and delete** all three named volumes (`llm-logs`, `alloy-data`, `loki-data`):

```bash
docker compose down -v
```
