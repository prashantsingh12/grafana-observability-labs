# Lab 20: Monitoring an AI Gateway in Grafana with LiteLLM & Cost Alerts

Monitor OpenAI-compatible routing, **automatic model fallbacks**, hourly **token cost burn rates**, and real **Grafana Unified Alerting webhook delivery** with **zero paid API keys and zero model downloads**. Model inference, provider `429/503` failures, and token prices are **simulated** (HTTP `200` with `simulated_http_status`), while **Prometheus `15s` scraping, PromQL burn-rate math, Grafana Unified Alerting (`noDataState: NoData`), and webhook alerts are 100% real**.

> **Reference config notice:** [litellm/config.yaml](litellm/config.yaml) is a **production reference starting point**, *not* a drop-in replacement for the Lab 20 simulator (`traffic.py` sends simulator-only `prompt`/`scenario`/`team` fields, and real LiteLLM uses slightly different metric/label names — see the mapping table below).
>
> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and enforce TLS/RBAC in production.

## Simulator → Real LiteLLM Metric Mapping

| Lab 20 Simulator Metric / Label | Real LiteLLM Proxy Equivalent |
| --- | --- |
| `litellm_spend_metric_total{team, served_model}` | `litellm_spend_metric_total{team, model}` |
| `litellm_proxy_total_requests_metric_total{status, served_model}` | `litellm_proxy_total_requests_metric_total{status_code, requested_model}` |
| `litellm_fallback_events_total` | `litellm_deployment_successful_fallbacks_total` + `litellm_deployment_failed_fallbacks_total` |
| `litellm_request_total_latency_metric_seconds` | `litellm_request_total_latency_metric` (no `_seconds` suffix) |
| `litellm_deployment_state{model}` | `litellm_deployment_state{litellm_model_name, model_id, api_provider}` |

## Key Terms (Plain English)

- **AI Gateway (LiteLLM Proxy):** One central front door between your apps and multiple AI providers (OpenAI, Anthropic, Gemini, Ollama) that handles keys, budgets, routing, and automatic failover.
- **Model Fallback:** Automatically switching from a failing or rate-limited model (`gpt-4o` returning `429`) to a backup model (`claude-3-5-sonnet` or local `llama-3.1-8b-local`).
- **Spend Burn Rate (`$/hr`):** A 2-minute rolling spend rate extrapolated across one hour (`rate(litellm_spend_metric_total[2m]) * 3600`) — *not* actual hourly spend or a guaranteed forecast.
- **AI FinOps (`Inform → Optimize → Operate`):** Giving engineering teams real-time spend visibility, routing routine tasks to cheaper/local models, and automating budget alerts.
- **`noDataState: NoData` + `AIGatewayTargetDown`:** Keeps missing telemetry visible *and* directly alerts on `up{job="litellm_gateway"} < 1`.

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

In a **second terminal**, verify endpoint readiness (not just container state) and confirm Prometheus has scraped `up == "1"` before generating traffic:

```bash
curl -s http://127.0.0.1:4000/health
curl -s http://127.0.0.1:9090/-/ready
curl -s http://127.0.0.1:5001/health
curl -s "http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22litellm_gateway%22%7D"
```

Open **`http://127.0.0.1:3000/d/lab20-litellm-gateway`**.

Trigger **each alert separately** so non-fallback spike requests don't dilute the 2-minute fallback ratio (use `py` on Windows if `python` is unavailable). Because `for: 30s` is evaluated every `20s`, an alert normally fires **~40s** after the first breaching tick plus `group_wait: 10s` (~50–60s total):

```bash
# Step A: Trigger AIGatewayHighFallbackRate (> 25%) — wait ~60s to see it fire!
python traffic.py --count 25 --mode fallback

# Step B: Trigger AIGatewayHourlySpendSpike (> $15/hr) — wait ~60s to see it fire!
python traffic.py --count 25 --mode spike
```

Inspect delivered webhook payloads (both `firing` and `resolved`) at **`http://127.0.0.1:5001/alerts`**.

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
