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

## Production-Ready Lab Standards

Every lab is built so a first-time learner can clone and run it locally with zero friction while following production hygiene:
- **Pinned UIDs & Git-controlled provisioning:** Datasources, dashboards, and alert rules live in Git alongside `docker-compose.yml` with fixed `uid` values.
- **Demo vs. production intervals documented:** Lab 01–02 use a fast `5s` scrape interval only for instant local demo feedback; Lab 03+ standardizes on **`15s`** (production teams use `15s`–`30s`) and portable `$__rate_interval` queries.
- **No paid keys required:** All labs — including Module 5 (LLM & AI Observability) — run with open-source simulators and optional local/cloud integrations.

---

## Progressive 20-Lab Curriculum (5 Modules)

| # | Phase | Difficulty | Lab Folder | Status |
|---|---|---|---|---|
| 01 | Module 1: Metrics & Dashboards | Beginner | [01-observability-101-metrics-app](labs/01-observability-101-metrics-app) | Ready |
| 02 | Module 1: Metrics & Dashboards | Beginner | [02-prometheus-grafana-docker](labs/02-prometheus-grafana-docker) | Ready |
| 03 | Module 1: Metrics & Dashboards | Beginner | [03-promql-essentials-traffic-lab](labs/03-promql-essentials-traffic-lab) | Ready |
| 04 | Module 1: Metrics & Dashboards | Beginner | [04-host-container-monitoring](labs/04-host-container-monitoring) | Ready |
| 05 | Module 2: Logs & Alerting | Beginner-Intermediate | [05-structured-logs-loki-alloy](labs/05-structured-logs-loki-alloy) | Ready |
| 06 | Module 2: Logs & Alerting | Beginner-Intermediate | [06-logql-hands-on-debugging](labs/06-logql-hands-on-debugging) | Ready |
| 07 | Module 2: Logs & Alerting | Beginner-Intermediate | [07-alerting-without-noise](labs/07-alerting-without-noise) | Ready |
| 08 | Module 2: Logs & Alerting | Beginner-Intermediate | [08-metrics-to-logs-correlation](labs/08-metrics-to-logs-correlation) | Ready |
| 09 | Module 3: Tracing & OpenTelemetry | Intermediate | [09-opentelemetry-two-service-tracing](labs/09-opentelemetry-two-service-tracing) | Ready |
| 10 | Module 3: Tracing & OpenTelemetry | Intermediate | [10-grafana-tempo-traceql](labs/10-grafana-tempo-traceql) | Ready |
| 11 | Module 3: Tracing & OpenTelemetry | Intermediate | [11-full-lgtm-exemplars-correlation](labs/11-full-lgtm-exemplars-correlation) | Ready |
| 12 | Module 3: Tracing & OpenTelemetry | Intermediate | [12-grafana-alloy-unified-collector](labs/12-grafana-alloy-unified-collector) | Ready |
| 13 | Module 4: Production SRE & GitOps | Production | [13-slos-slis-error-budgets](labs/13-slos-slis-error-budgets) | Ready |
| 14 | Module 4: Production SRE & GitOps | Production | [14-high-cardinality-recording-rules](labs/14-high-cardinality-recording-rules) | Ready |
| 15 | Module 4: Production SRE & GitOps | Production | [15-k6-load-testing-live-dashboards](labs/15-k6-load-testing-live-dashboards) | Ready |
| 16 | Module 4: Production SRE & GitOps | Production | [16-dashboards-as-code-gitops](labs/16-dashboards-as-code-gitops) | Ready |
| 17 | Module 5: LLM & AI Observability | Production | [17-llm-metrics-ttft-cost-grafana](labs/17-llm-metrics-ttft-cost-grafana) | Ready |
| 18 | Module 5: LLM & AI Observability | Production | [18-llm-tracing-rag-otel-tempo](labs/18-llm-tracing-rag-otel-tempo) | Ready |
| 19 | Module 5: LLM & AI Observability | Production | [19-llm-logs-pii-redaction-loki](labs/19-llm-logs-pii-redaction-loki) | Ready |
| 20 | Module 5: LLM & AI Observability | Production | [20-litellm-gateway-grafana-alerts](labs/20-litellm-gateway-grafana-alerts) | Ready |

## Bonus Deep-Dive Labs

| # | Topic | Difficulty | Lab Folder | Status |
|---|---|---|---|---|
| Bonus 01 | Alerting Fundamentals (UI) | Beginner | [bonus-01-grafana-alerting-101-ui-guide](labs/bonus-01-grafana-alerting-101-ui-guide) | Ready |
| Bonus 02 | Multi-Channel Alerting & Troubleshooting | Beginner-Intermediate | [bonus-02-grafana-alerting-102-multi-channel](labs/bonus-02-grafana-alerting-102-multi-channel) | Ready |
| Bonus 03 | Alloy Tail Sampling & Late-Arriving Spans | Intermediate-Production | [bonus-03-alloy-tail-sampling-late-spans](labs/bonus-03-alloy-tail-sampling-late-spans) | Ready |

## Reusable Production Templates

- **[Alerting Starter Pack (Grafana 13.4)](templates/alerting-starter-pack):** Drop-in YAML templates for **CPU, Memory, Disk, Response Time (p95), HTTP 5xx, and Host Down** across Windows (`windows_exporter` v0.31+), Linux (`node_exporter`), and APIs—plus reusable contact points, policies, and message templates.
