# Lab 04: Monitor Linux & Docker in Grafana with Node Exporter & cAdvisor

In this lab, you run **Node Exporter** (host CPU, memory, disk, and network metrics) and **cAdvisor** (per-container CPU, working-set memory, and CFS throttling metrics) alongside a resource-constrained workload container (`0.50` CPU, `128 MiB` RAM), Prometheus (`15s` production-standard scrape interval), and a provisioned **USE Method** Grafana dashboard.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for the zero-dependency `traffic.py` CPU/memory load simulator)

## Files in This Lab

- `app.py` — Minimal Python HTTP workload service (`/health`, `/burn/cpu`, `/burn/memory`) running with `0.50` CPU and `128m` memory limits
- `Dockerfile` — Builds the lightweight `lab04-workload-api` image
- `traffic.py` — Zero-dependency concurrent traffic simulator to trigger container CPU throttling and working-set memory spikes
- `prometheus.yml` — Scrapes `node-exporter:9100`, `cadvisor:8080`, and `localhost:9090` every `15s` (production baseline)
- `grafana/provisioning/datasources/prometheus.yml` — Auto-registers Prometheus with pinned `uid: prometheus`
- `grafana/provisioning/dashboards/dashboards.yml` — Auto-loads dashboards into the **Observability Labs** folder
- `grafana/dashboards/host-container-use.json` — 8-panel USE Method dashboard (`uid: host-container-use-lab04`) using `$__rate_interval`
- `USE_CHEATSHEET.md` — Copy-paste USE Method PromQL reference for Host & Container debugging
- `docker-compose.yml` — Runs `node-exporter` (`:9100`), `cadvisor` (`:8080`), `workload` (`:8000`), `prometheus` (`:9090`), and `grafana` (`:3000`)

## Quickstart (3 Steps)

### 1. Clone and enter the lab folder

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/04-host-container-monitoring
```

### 2. Start the stack

```bash
docker compose up --build
```

Healthy output shows `lab04-node-exporter` listening on `:9100`, `lab04-cadvisor` starting on `:8080`, `lab04-workload-api` listening on `0.0.0.0:8000`, `lab04-prometheus` reporting `Server is ready to receive web requests`, and `lab04-grafana` reporting `HTTP Server Listen ... address=[::]:3000`.

### 3. Generate CPU & memory saturation

In a second terminal inside `labs/04-host-container-monitoring`:

```bash
python traffic.py
```

Wait ~30–45 seconds (2–3 `15s` scrapes) so `rate()` windows populate, then open:

- **Grafana:** `http://localhost:3000` (anonymous Admin enabled locally; no password needed) -> **Dashboards** -> **Observability Labs** -> **Lab 04 — Host & Container USE Dashboard (Node Exporter + cAdvisor)**
- **Prometheus UI:** `http://localhost:9090` (check `Status -> Targets` or test queries from `USE_CHEATSHEET.md`)
- **cAdvisor UI:** `http://localhost:8080`
- **Node Exporter `/metrics`:** `http://localhost:9100/metrics`

## Clean Up

Stop containers and remove temporary volumes:

```bash
docker compose down -v
```

## Moving This Stack to Production

1. **Drop `privileged: true` on cAdvisor and lock down host mounts:** Grant only the minimal read-only mounts and Linux capabilities needed, or collect container metrics via an unprivileged agent/kubelet endpoint.
2. **Keep `15s`–`30s` scrape intervals & `$__rate_interval`:** Standard `15s` scrapes bound TSDB growth across large fleets while keeping `rate()` charts portable via `$__rate_interval`.
3. **Keep pinned UIDs, retention & Grafana auth hardening:** `uid: prometheus` and `uid: host-container-use-lab04` live in Git; disable `GF_AUTH_ANONYMOUS_ENABLED=true`, configure `--storage.tsdb.retention.time`, and enforce resource limits on Prometheus and Grafana.
