# Lab 08: Grafana Metrics-to-Logs Correlation for Faster Debugging

In this lab, you align **`service` and `env` labels** across **Prometheus** and **Grafana Loki** (via **Grafana Alloy**) and configure both **Data Links** and **Derived Fields** so you can jump straight from a 5xx latency spike to the exact failing `request_id` logs in two clicks.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `spike_demo.py`)

## Quick Start

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/08-metrics-to-logs-correlation
docker compose up --build
```

In a second terminal inside the same folder:

```bash
python spike_demo.py --mode spike --duration 120
```

## Try All 3 Correlation Flows in Grafana

Open `http://localhost:3000/d/metrics-logs-correlation-lab08` (`Dashboards -> Observability Labs -> Lab 08 — Metrics-to-Logs Correlation`):

1. **Data Link pivot (Dashboard -> Loki Explore):** Click any data point on **HTTP 5xx Error Rate (%) by Service** and select **Inspect ERROR Logs in Loki Explore**—Grafana automatically carries over `service`, `env`, and the exact chart time range.
2. **Split View in Explore:** Open **Explore**, switch to **Split**, put **Prometheus** on the left and **Loki** on the right, and click **Link time ranges** so zooming into a spike filters both panes together.
3. **Derived Field (`request_id`) drill-down:** Expand any `ERROR` log line in Loki Explore and click **Filter All Logs for Request** next to `RequestID` to view the full story (`Starting checkout` -> `Checkout failed`) sharing that `request_id`.

To return traffic to healthy baseline:

```bash
python spike_demo.py --mode recover --duration 60
```

## Clean Up

```bash
docker compose down -v
```

## Moving This Stack to Production

1. **Enforce a shared label taxonomy:** Standardize `service`, `env`, and `cluster` across Prometheus relabeling and Alloy log pipelines so dashboards and alerts correlate automatically across every team.
2. **Pin UIDs & provisioning in Git:** Keep datasource UIDs (`prometheus`, `loki`), `derivedFields`, dashboard JSON (`uid: metrics-logs-correlation-lab08`), and alert rules in Git alongside `docker-compose.yml`.
3. **Harden Grafana & storage:** Set `GF_AUTH_ANONYMOUS_ENABLED=false`, configure TSDB/Loki retention limits, and move Loki storage to S3 or GCS.
