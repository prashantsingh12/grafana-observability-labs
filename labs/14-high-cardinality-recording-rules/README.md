# Lab 14: Fixing High Cardinality in Prometheus & Grafana with Recording Rules

Trigger a **safe, capped high-cardinality explosion** (`user_id` + `request_id` labels on `api_requests_bad_total`, capped at `4,000` label sets ≈ `8,000` series including Python's `_created` series), inspect the impact in **Prometheus `/tsdb-status`** and **Grafana**, stop ingestion safely with **`metric_relabel_configs` (`action: drop`)**, and precompute fast dashboard queries with **recording rules** (`recording_rules.yml`).

> **Local-only lab security:** All published ports bind to `127.0.0.1`. Anonymous Admin in Grafana and `--web.enable-lifecycle` (`POST /-/reload`) on Prometheus are strictly for local learning—disable/restrict both in production.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`, uses standard library only)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/14-high-cardinality-recording-rules
docker compose up --build
```

In a second terminal:

```bash
# 1. Trigger a bounded cardinality spike (800 unique user_id/request_id series)
python traffic.py --mode explode --count 800

# 2. Check current Prometheus TSDB series & memory breakdown anytime
python traffic.py --mode check
```

## Emergency Relabel Fix (Drop Toxic Metric)

1. Open `prometheus.yml` and uncomment the `metric_relabel_configs` block (`action: drop` on `api_requests_bad_(total|created)`).
2. Reload Prometheus without restarting:
   ```bash
   curl -X POST http://127.0.0.1:9090/-/reload
   ```
3. Run `python traffic.py --mode check` after 15–30s. New bad series stop immediately (instant queries clear after ~5m staleness), while already-ingested series stay in `/tsdb-status` until head-block compaction (~2 hours). *(Why `action: drop` and not `labeldrop`? Dropping `user_id`/`request_id` from scraped series collapses distinct lines into duplicate-sample collisions that Prometheus rejects!)*

## Verify in Grafana & Prometheus

- **Grafana Dashboard:** `http://127.0.0.1:3000/d/lab14-cardinality-rules`
- **Prometheus TSDB Status:** `http://127.0.0.1:9090/tsdb-status`
- **Prometheus Recording Rules:** `http://127.0.0.1:9090/rules`
- **App Cardinality Status:** `http://127.0.0.1:8000/cardinality`

## Teardown

```bash
docker compose down -v
```
