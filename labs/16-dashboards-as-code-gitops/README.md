# Lab 16: Grafana Dashboards as Code — GitOps Provisioning & Helm Overview

Eliminate ClickOps drift by managing **Grafana dashboards, folders, and data sources in Git**. This lab pairs immutable file provisioning (`allowUiUpdates: false`, `foldersFromFilesStructure: true`, pinned UIDs) with a zero-dependency **CI validator** (`ci/validate_dashboards.py`) and reference **Kubernetes Helm values + ConfigMap sidecar** manifests.

> **Local-only lab security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and inject credentials via a secret manager (`existingSecret`) in production.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for running `ci/validate_dashboards.py` locally)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/16-dashboards-as-code-gitops
python ci/validate_dashboards.py
docker compose up --build
```

The FastAPI target (`app/app.py`) includes a lightweight background traffic simulator (~5 req/s across `/checkout`, `/catalog`, `/search`) so both dashboards populate automatically with zero extra scripts.

## Verify in Grafana & Prometheus

- **Platform Folder Dashboard:** `http://127.0.0.1:3000/d/lab16-platform-health`
- **SRE Folder Dashboard:** `http://127.0.0.1:3000/d/lab16-sre-golden`
- **Prometheus UI:** `http://127.0.0.1:9090`
- **API Health:** `http://127.0.0.1:8000/health`

**Try verifying GitOps immutability:**
1. Open **Dashboards** in Grafana — verify the folders **`platform`** and **`sre`** were auto-created from `grafana/dashboards/platform/` and `grafana/dashboards/sre/`.
2. Open either dashboard — verify edits/save are disabled because `allowUiUpdates: false` and `editable: false` keep Git as the single source of truth.
3. Inspect `helm/values.yaml` and `helm/dashboard-configmap.yaml` to see how ArgoCD or Flux delivers the exact same JSON dashboards into Kubernetes via the Grafana sidecar (`grafana_dashboard: "1"`).

## Teardown

```bash
docker compose down -v
```
