# Lab 20: Monitoring an AI Gateway in Grafana with LiteLLM & Cost Alerts

Monitor OpenAI-compatible routing, **automatic model fallbacks**, hourly **token cost burn rates**, and real **Grafana Unified Alerting webhook delivery** with **zero paid API keys and zero model downloads**. Model inference, provider `429/503` failures, and token prices are **simulated**, while **Prometheus `15s` scraping, PromQL burn-rate math, Grafana Unified Alerting (`noDataState: NoData`), and webhook alerts are 100% real**.

When moving to production with the real **LiteLLM Proxy**, swap the simulator container using the included reference config [litellm/config.yaml](litellm/config.yaml).

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and enforce TLS/RBAC in production.

## Key Terms (Plain English)

- **AI Gateway (LiteLLM Proxy):** One central front door between your apps and multiple AI providers (OpenAI, Anthropic, Gemini, Ollama) that handles keys, budgets, routing, and automatic failover.
- **Model Fallback:** Automatically switching from a failing or rate-limited model (`gpt-4o` returning `429`) to a backup model (`claude-3-5-sonnet` or local `llama-3.1-8b-local`) so users stay online.
- **Spend Burn Rate (`$/hr`):** Projecting your current token spend speed over one hour (`rate(litellm_spend_metric_total[2m]) * 3600`) so runaway loops wake you up *before* the monthly invoice arrives.
- **AI FinOps (`Inform → Optimize → Operate`):** Giving engineering teams real-time spend visibility, routing routine tasks to cheaper/local models, and automating budget alerts.
- **`noDataState: NoData` / `execErrState: Error`:** Alerting settings that *refuse* to hide broken Prometheus scrapes or missing metrics behind a fake green `OK`.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (optional, for running `traffic.py` and host unit tests)
- Free local ports: `3000`, `4000`, `5001`, `9090` *(stop earlier labs first if any port is busy)*

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/20-litellm-gateway-grafana-alerts
docker compose up --build
```

In a **second terminal**, verify readiness:

```bash
docker compose ps
```

| Service | Readiness URL |
| --- | --- |
| AI Gateway health & metrics | `http://127.0.0.1:4000/health` & `/metrics` |
| Alert Webhook receiver | `http://127.0.0.1:5001/alerts` |
| Prometheus UI | `http://127.0.0.1:9090/-/ready` |
| Grafana Dashboard | `http://127.0.0.1:3000/d/lab20-litellm-gateway` |

Trigger automatic model fallbacks and a runaway-cost spike (on Windows, use `py` if `python` is unavailable):

```bash
python traffic.py --count 12 --mode fallback
python traffic.py --count 25 --mode spike
```

Wait ~60 seconds (two `15s` scrapes + `30s` alert pending window), then inspect the fired alert payload at **`http://127.0.0.1:5001/alerts`** and watch **`AIGatewayHourlySpendSpike`** turn **Firing** inside Grafana!

Run unit tests inside the container:

```bash
docker compose exec litellm-gateway python -m unittest -v test_gateway.py
```

## Teardown

Stop containers while keeping Prometheus data (`prometheus-data`):

```bash
docker compose down
```

Stop containers **and delete** the named Prometheus volume:

```bash
docker compose down -v
```
