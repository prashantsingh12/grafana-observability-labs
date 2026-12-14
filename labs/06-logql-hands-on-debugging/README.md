# Lab 06: Grafana Loki LogQL Hands-On — Filter Errors & Graph Error Rates

In this lab, you run an Order & Payment FastAPI service (`orders-api`) emitting structured JSON logs, ship them through **Grafana Alloy** into **Grafana Loki**, and use **LogQL** to filter failures, isolate slow requests, and graph error rates and p95 latency straight from logs.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`)

## Quick Start

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/06-logql-hands-on-debugging
docker compose up --build
```

In a second terminal inside the same folder, generate mixed traffic (and optionally trigger an error spike):

```bash
python traffic.py
python traffic.py --burst-errors --count 40
```

## Verify Everything Works

- **App endpoint:** `http://localhost:8000/health` -> returns `{"status":"ok","service":"orders-api"}`.
- **Grafana Alloy UI:** `http://localhost:12345` -> shows `orders_logs -> orders_api -> parse_json -> local_loki` in green **Healthy** state.
- **Loki readiness check:** `http://localhost:3100/ready` -> returns `ready`.
- **Grafana Dashboard:** Open `http://localhost:3000` (anonymous Admin enabled locally) -> **Dashboards** -> **Observability Labs** -> **Lab 06 — LogQL Filtering & Logs-to-Metrics**.

## Try the LogQL Cheatsheet

Open [LOGQL_CHEATSHEET.md](LOGQL_CHEATSHEET.md) and paste queries into **Grafana Explore** (`http://localhost:3000/explore`), starting with:

```logql
{service="orders-api"} != "Health check passed" | json | status >= 500
sum by (error_code) (rate({service="orders-api", level="ERROR"} | json | error_code != "" [$__interval]))
```

## Clean Up

```bash
docker compose down -v
```

## Moving This Stack to Production

1. **Filter before parsing:** Always narrow with stream selectors (`{service="orders-api"}`) and fast line filters (`!=`, `|=`) before running `| json` so Loki avoids parsing irrelevant lines.
2. **Use recording rules for heavy log metrics:** When LogQL metric dashboards scan gigabytes of logs per minute, pre-compute them with Loki ruler recording rules into Prometheus/Mimir.
3. **Lock down Grafana & storage:** Disable `GF_AUTH_ANONYMOUS_ENABLED=true`, configure durable object storage (S3/GCS) in `loki-config.yml`, and enforce container CPU/memory limits.
