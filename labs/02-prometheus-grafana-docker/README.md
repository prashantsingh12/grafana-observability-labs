# Lab 02: Prometheus + Grafana Local Lab — Four Golden Signals Dashboard

In this lab, you add **Grafana** on top of FastAPI + Prometheus and auto-provision both the Prometheus data source and a **4-panel Golden Signals dashboard** with zero manual clicking.

## Files in This Lab

- `app.py` — FastAPI app exposing `/health`, `/orders`, `/slow`, `/error`, and `/metrics`
- `prometheus.yml` — Scrapes `app:8000/metrics` every 5 seconds
- `grafana/provisioning/datasources/prometheus.yml` — Registers `http://prometheus:9090` automatically on boot
- `grafana/provisioning/dashboards/dashboards.yml` — Loads dashboard JSON files from `/var/lib/grafana/dashboards`
- `grafana/dashboards/golden-signals.json` — Pre-wired 4-panel dashboard (**Traffic**, **Error Rate %**, **p95 Latency**, **Up / Down**)
- `docker-compose.yml` — Runs `app` (`:8000`), `prometheus` (`:9090`), and `grafana` (`:3000`)
- `traffic.py` — Sends mixed normal, slow, and 500 error requests

## Step 1: Start the Stack

```bash
docker compose up --build
```

## Step 2: Generate Traffic

In a second terminal inside this folder:

```bash
python traffic.py --count 0
```

## Step 3: Open Your Auto-Provisioned Dashboard

1. Open `http://localhost:3000` (anonymous Admin login is enabled for local learning).
2. Click **Dashboards** -> **Observability Labs** -> **Orders API — Four Golden Signals**.
3. Watch **Traffic (RPS)**, **Error Rate (%)**, **p95 Request Latency**, and **Service Status (`UP`)** update live every 5 seconds.

## Step 4: Clean Up

```bash
docker compose down
```

## Moving This Stack to Production

1. **Scrape & rate intervals:** Raise `scrape_interval` and `evaluation_interval` from `5s` (demo-only) to `15s`–`30s` and switch panel queries to `$__rate_interval` so graphs stay accurate and storage/CPU remain bounded.
2. **Version-controlled UIDs & alerts:** Keep datasource `uid: prometheus`, dashboard `"uid": "orders-golden-signals"`, and Grafana alert rule YAML files under Git alongside `docker-compose.yml`.
3. **Security & retention:** Disable `GF_AUTH_ANONYMOUS_ENABLED=true` in Grafana and configure TSDB retention (`--storage.tsdb.retention.time`) on Prometheus.
