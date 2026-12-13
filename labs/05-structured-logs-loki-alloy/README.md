# Lab 05: Structured JSON Logs in Grafana Loki with Grafana Alloy

In this lab, you build a complete structured logging pipeline: a Python FastAPI app (`orders-api`) emits single-line JSON logs, **Grafana Alloy** tails and parses low-cardinality labels (`level`, `service`, `env`), **Grafana Loki** stores them with TSDB `v13`, and **Grafana** displays live log streams and error rates with zero manual UI clicking.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`)

## Quick Start

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/05-structured-logs-loki-alloy
docker compose up --build
```

In a second terminal inside the same folder:

```bash
python traffic.py
```

## Verify Everything Works

- **App logs (stdout JSON):** `docker compose logs -f app` -> prints single-line JSON objects with `timestamp`, `level`, `service`, `env`, `route`, `status`, `latency_ms`, `request_id`, and `user_id`.
- **Grafana Alloy UI:** `http://localhost:12345` -> shows the live `orders_logs -> orders_api -> parse_json -> local_loki` component graph in green **Healthy** state.
- **Loki readiness check:** `http://localhost:3100/ready` -> returns `ready`.
- **Grafana Dashboard:** Open `http://localhost:3000` (anonymous Admin enabled locally) -> **Dashboards** -> **Observability Labs** -> **Lab 05 — Structured JSON Logs (Loki + Alloy)**.

### Sample LogQL Queries to Try in Grafana Explore

```logql
{service="orders-api"} | json
{service="orders-api", level="ERROR"} | json | error_code="PAYMENT_GATEWAY_TIMEOUT"
sum by (level) (rate({service="orders-api"}[$__interval]))
```

## Clean Up

```bash
docker compose down -v
```

## Moving This Stack to Production

1. **Keep Loki labels low-cardinality:** Only index `service`, `env`, and `level` (keep `request_id`, `user_id`, and `trace_id` inside the JSON body or Structured Metadata).
2. **Use durable object storage:** Switch `schema_config` / `storage_config` from local `filesystem` to S3, GCS, or Azure Blob Storage in production clusters.
3. **Lock down Grafana & PII:** Disable `GF_AUTH_ANONYMOUS_ENABLED=true`, enforce retention limits (`retention_period`), and mask/drop PII fields inside Alloy `loki.process` before logs leave the host.
