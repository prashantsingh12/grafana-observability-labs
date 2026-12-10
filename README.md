# Grafana & Observability: Zero to Production

Hands-on, step-by-step labs accompanying the Dev.to series **"Grafana & Observability: Zero to Production"** by [Prashant Singh](https://github.com/prashantsingh12).

Every lab is self-contained and runs locally with **Docker Desktop** and **Python 3**.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for local traffic/test helper scripts)

## Quick Start (Lab 01)

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/01-observability-101-metrics-app
docker compose up --build
```

In a second terminal:

```bash
python traffic.py
```

Then open:
- App metrics endpoint: `http://localhost:8000/metrics`
- Prometheus UI: `http://localhost:9090`

---

## Progressive 16-Lab Curriculum

| # | Phase | Difficulty | Lab Folder | Status |
|---|---|---|---|---|
| 01 | Foundations: Metrics & Dashboards | Beginner | [01-observability-101-metrics-app](labs/01-observability-101-metrics-app) | Ready |
| 02 | Foundations: Metrics & Dashboards | Beginner | [02-prometheus-grafana-docker](labs/02-prometheus-grafana-docker) | Ready |
| 03 | Foundations: Metrics & Dashboards | Beginner | `03-promql-essentials-traffic-lab` | Upcoming |
| 04 | Foundations: Metrics & Dashboards | Beginner | `04-host-container-monitoring` | Upcoming |
| 05 | Logs & Alerting | Beginner-Intermediate | `05-structured-logs-loki-alloy` | Upcoming |
| 06 | Logs & Alerting | Beginner-Intermediate | `06-logql-hands-on-debugging` | Upcoming |
| 07 | Logs & Alerting | Beginner-Intermediate | `07-alerting-without-noise` | Upcoming |
| 08 | Logs & Alerting | Beginner-Intermediate | `08-metrics-to-logs-correlation` | Upcoming |
| 09 | Distributed Tracing & OpenTelemetry | Intermediate | `09-opentelemetry-two-service-tracing` | Upcoming |
| 10 | Distributed Tracing & OpenTelemetry | Intermediate | `10-grafana-tempo-traceql` | Upcoming |
| 11 | Distributed Tracing & OpenTelemetry | Intermediate | `11-full-lgtm-exemplars-correlation` | Upcoming |
| 12 | Distributed Tracing & OpenTelemetry | Intermediate | `12-grafana-alloy-unified-collector` | Upcoming |
| 13 | Production & Interview Scenarios | Production | `13-slos-slis-error-budgets` | Upcoming |
| 14 | Production & Interview Scenarios | Production | `14-high-cardinality-recording-rules` | Upcoming |
| 15 | Production & Interview Scenarios | Production | `15-k6-load-testing-live-dashboards` | Upcoming |
| 16 | Production & Interview Scenarios | Production | `16-dashboards-as-code-gitops` | Upcoming |
