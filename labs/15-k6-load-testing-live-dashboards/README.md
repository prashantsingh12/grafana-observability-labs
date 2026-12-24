# Lab 15: Load Testing with Grafana k6 and Live Performance Dashboards

Run a **ramping-VU load test** with **Grafana k6** (`grafana/k6:0.55.0`), enforce **CI pass/fail thresholds** (`p(95) < 350ms`, failed rate `< 2%`), and stream live metrics via **Prometheus Remote Write** into a provisioned **Grafana dashboard** showing client-side latency right beside server-side saturation.

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always run load tests against dedicated staging environments—never uncoordinated against production.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose` — no local k6 install needed!)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/15-k6-load-testing-live-dashboards
docker compose up --build
```

In a second terminal, once `http://127.0.0.1:8000/health` returns `{"status":"ok",...}` (Docker Compose `depends_on` does not wait for app or Prometheus readiness), run the 85-second ramping-VU stress test and stream live metrics to Prometheus:

```bash
docker compose run --rm k6 run -o experimental-prometheus-rw --tag testid=run-01 /scripts/load_test.js
```

*(Use a unique `--tag testid=...` per sequential run. Expect **exit code `0`** if all thresholds pass, or **exit code `99`** specifically on threshold breach—`p(95)<350`, `rate<0.02`, or `checks>0.98`—ideal for failing a CI/CD gate automatically!)*

## Verify in Grafana & Prometheus

- **Live k6 Dashboard:** `http://127.0.0.1:3000/d/lab15-k6-live-loadtest`
- **Prometheus UI:** `http://127.0.0.1:9090`
- **Catalog API Health:** `http://127.0.0.1:8000/health`

**Expected progression:** `catalog-api` deliberately simulates concurrency-dependent latency and HTTP `503` load shedding to demonstrate saturation patterns (rather than benchmarking raw FastAPI capacity). At 20 VUs, latency stays ~100–120ms with 0 errors. During the 25s hold at 35 VUs, `catalog_in_flight_requests` crosses 15 (queuing delay) and 30 (HTTP `503` shedding), pushing `p95` past `350ms` so k6 exits with code `99`.

**Notes on scope & intervals:** Use the **Test Run** (`$testid`) dropdown to isolate client-side k6 panels (server-side metrics are not tagged by `testid` and are shared across sequential runs). `scrape_interval: 5s` is tuned for this 85s local demo so `$__rate_interval` (`~20s`) resolves each ramp stage clearly; use `15s–30s` in production.

*Tip:* You can also import Grafana's official community dashboard ID **`19665`** (*k6 Prometheus*) against the same Prometheus data source.

## Teardown

```bash
docker compose down -v
```
