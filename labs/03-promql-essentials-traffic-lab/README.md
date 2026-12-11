# Lab 03: PromQL Essentials for Grafana (`rate()`, `sum by`, and `p95` Latency)

In this lab, you run a multi-route FastAPI Shop API (`/catalog`, `/cart`, `/checkout`, `/health`) alongside Prometheus (`15s` production-standard scrape interval) and a provisioned Grafana dashboard to master **Instant vs. Range Vectors**, **`rate()`**, **`sum by`**, and **`histogram_quantile()`**.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for the zero-dependency `traffic.py` simulator)

## Files in This Lab

- `app.py` — Multi-route FastAPI app with distinct latency/error profiles (`/catalog`, `/cart`, `/checkout`, `/health`, `/metrics`)
- `traffic.py` — Weighted multi-route traffic simulator (`50% /catalog`, `25% /cart`, `20% /checkout`, `5% /health`)
- `prometheus.yml` — Scrapes `app:8000/metrics` every `15s` (production baseline)
- `grafana/provisioning/datasources/prometheus.yml` — Auto-registers Prometheus with pinned `uid: prometheus`
- `grafana/provisioning/dashboards/dashboards.yml` — Auto-loads dashboards into the **Observability Labs** folder
- `grafana/dashboards/promql-essentials.json` — 5-panel PromQL Essentials dashboard (`uid: promql-essentials-lab03`) using `$__rate_interval`
- `PROMQL_CHEATSHEET.md` — Copy-paste PromQL reference for Prometheus UI and Grafana Explore
- `docker-compose.yml` — Runs `app` (`:8000`), `prometheus` (`:9090`), and `grafana` (`:3000`)

## Quickstart (3 Steps)

### 1. Clone and enter the lab folder

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/03-promql-essentials-traffic-lab
```

### 2. Start the stack

```bash
docker compose up --build
```

Healthy output shows `lab03-shop-api` listening on `0.0.0.0:8000`, `lab03-prometheus` reporting `Server is ready to receive web requests`, and `lab03-grafana` reporting `HTTP Server Listen ... address=[::]:3000`.

### 3. Generate multi-route traffic

In a second terminal inside `labs/03-promql-essentials-traffic-lab`:

```bash
python traffic.py
```

Wait ~30–45 seconds (2–3 `15s` scrapes) so `rate()` windows fill smoothly, then open:

- **Grafana:** `http://localhost:3000` (anonymous Admin enabled locally; no password needed) -> **Dashboards** -> **Observability Labs** -> **Lab 03 — PromQL Essentials (rate, sum by, p95)**
- **Prometheus UI:** `http://localhost:9090` (test raw PromQL queries from `PROMQL_CHEATSHEET.md`)
- **App `/metrics`:** `http://localhost:8000/metrics`

## Clean Up

Stop containers and remove temporary volumes:

```bash
docker compose down -v
```

## Moving This Stack to Production

1. **Keep `15s`–`30s` scrape intervals & `$__rate_interval`:** Do not drop `scrape_interval` below `15s` globally unless you have strict sub-second requirements; `$__rate_interval` keeps Grafana panels portable across environments.
2. **Keep pinned UIDs & alert rules in Git:** `uid: prometheus` and `uid: promql-essentials-lab03` are version-controlled alongside `docker-compose.yml`.
3. **Lock down Grafana & TSDB retention:** Disable `GF_AUTH_ANONYMOUS_ENABLED=true`, configure `--storage.tsdb.retention.time` on Prometheus, and set CPU/memory limits in Compose/Kubernetes.
