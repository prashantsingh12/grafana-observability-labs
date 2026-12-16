# Lab 07: Grafana Alerting Without Noise — Rules, Grouping & Webhooks

In this lab, you provision **Grafana Unified Alerting** as code across **both Prometheus metrics (`HighHTTP5xxErrorRate`) and Loki logs (`OrderErrorLogBurst`)**, route grouped notifications to a local Python webhook receiver, and watch alerts move through **Normal -> Pending (`for: 1m`) -> Firing -> Resolved**.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `fault_inject.py`)

## Quick Start

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/07-alerting-without-noise
docker compose up --build
```

In a second terminal inside the same folder:

1. **Trigger an outage (keep running ~240 seconds so `for: 1m` completes while traffic continues):**
   ```bash
   python fault_inject.py --mode outage --duration 240
   ```
2. **Watch alerts transition & fire:**
   - Grafana Alert Rules UI: `http://localhost:3000/alerting/list`
   - Grafana Alerting Dashboard: `http://localhost:3000/d/alerting-overview-lab07`
   - Local webhook receiver logs: `docker compose logs -f webhook`
   - Webhook JSON history in browser: `http://localhost:5001/alerts`
3. **While the outage script is still running and alerts are firing, clear the fault from a third terminal to trigger a `RESOLVED` webhook** *(note: stopping the outage script on its own also lets `[1m]` queries drop below threshold within ~1 minute)*:
   ```bash
   python fault_inject.py --mode recover --duration 95
   ```

## Clean Up

```bash
docker compose down -v
```

## Moving This Stack to Production

1. **Right-size pending & scrape intervals:** Keep Prometheus at `15s`–`30s` and raise `for:` windows from `1m` (demo) to `3m`–`5m` so brief restarts never wake an on-call engineer.
2. **Pin UIDs & alert rules in Git:** Keep `contact-points.yml`, `policies.yml`, `rules.yml`, and datasource UIDs (`prometheus`, `loki`) under version control alongside Compose.
3. **Harden Grafana & secrets:** Set `GF_AUTH_ANONYMOUS_ENABLED=false` in production and store Slack/PagerDuty webhook URLs in environment variables rather than plain YAML.
