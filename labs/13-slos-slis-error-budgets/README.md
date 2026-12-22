# Lab 13: SLOs, SLIs & Error Budgets in Grafana (99.9% Reliability)

Measure a **99.9% Availability SLO** (`0.001` error budget = `43.2` minutes/month) using **Prometheus recording rules** (`slo_rules.yml`), a provisioned **Grafana SLO & Error Budget dashboard**, and **multi-window burn-rate alerts** (`14.4x` fast burn page, `6x` slow burn warning) — plus a synthetic error injector (`traffic.py`).

> **Local-only lab security:** All published ports bind to `127.0.0.1` and Grafana enables anonymous Admin strictly for local learning. Set `GF_AUTH_ANONYMOUS_ENABLED=false` in production.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`, uses standard library only)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/13-slos-slis-error-budgets
docker compose up --build
```

In a second terminal, run the 3-phase SLO lifecycle:

```bash
# 1. Healthy baseline (100% availability, 0x burn)
python traffic.py --mode healthy --duration 60

# 2. Inject 5% HTTP 500s (50x burn rate — triggers CheckoutSLOFastBurnCritical)
python traffic.py --mode burn --error-rate 0.05 --duration 180

# 3. Reset errors to 0% (5m window drops and alert auto-resolves)
python traffic.py --mode recover --duration 120
```

## Verify in Grafana & Prometheus

- **SLO & Error Budget Dashboard:** `http://127.0.0.1:3000/d/lab13-slo-error-budget`
- **Multi-Window Burn-Rate Alerts:** `http://127.0.0.1:3000/alerting/list`
- **Prometheus Recording Rules:** `http://127.0.0.1:9090/rules`
- **Checkout API Health:** `http://127.0.0.1:8000/health`

*Note:* Production teams compute error budget remaining over a rolling `30d` (or `28d`) window; this lab uses a `1h` window so you can watch the gauge move live within minutes.

## Teardown

```bash
docker compose down -v
```
