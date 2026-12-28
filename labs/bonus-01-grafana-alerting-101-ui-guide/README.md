# Bonus Lab 1: Grafana Alerting 101 — A Click-by-Click UI Guide

Coming from **SolarWinds or classic infrastructure monitoring**, setting up your first alert in Grafana can feel confusing because Grafana splits **one SolarWinds alert form** into **four separate building blocks**.

This lab gives you a **completely unlocked Grafana 11.4 Alerting sandbox** (zero pre-provisioned alert YAML) with two simulated servers (`web-01` and `db-01`) and a local webhook receiver so you can click through every screen yourself, watch a real multi-dimensional alert fire, receive `Test` / `FIRING` / `RESOLVED` webhooks, and learn how to pause maintenance noise with **Silences**.

> **Local-only sandbox security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and enforce TLS/RBAC in production.

## SolarWinds / Classic Monitoring to Grafana Mapping

| Classic Monitoring (SolarWinds) | Grafana Unified Alerting | What It Does |
| --- | --- | --- |
| Alert Action (Email / Webhook) | **Contact point** | *Where* notifications are sent |
| Action Routing / Trigger Rules | **Notification policy** | *Which* alerts go to which Contact Point (matched by labels) |
| Trigger Condition + Reset | **Alert rule (`A → B → C`)** | *When* a metric/log crosses a threshold |
| Unmanage / Mute Node | **Silence** (or **Mute timing**) | Pause notifications during maintenance |

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `trigger.py` and host unit tests)
- Free local ports: `3000`, `5001`, `8000`, `9090`

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/bonus-01-grafana-alerting-101-ui-guide
docker compose up --build
```

In a **second terminal**, verify endpoint readiness and confirm Prometheus has scraped `up == "1"`:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:9090/-/ready
curl -s http://127.0.0.1:5001/health
curl -s "http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22server_sim%22%7D"
```

Open **`http://127.0.0.1:3000`** to view the starter **Server Health Sandbox** dashboard (`web-01` and `db-01`).

## Click-by-Click UI Checklist (Grafana 11.4.0)

1. **Contact point (`Alerting → Contact points`):** Click **`+ Create contact point`** → **Name** `Ops-Webhook`, **Integration** `Webhook`, **URL** `http://webhook:5001/alerts` → click **Test** → **Send test notification** *(verify HTTP 200)* → **Save contact point**.
2. **Notification policy (`Alerting → Notification policies`):** Under **Default policy**, click **`+ New child policy`** → **Matching labels**: `team` `=` `ops`, **Contact point** `Ops-Webhook`, toggle **Override general timings** (`Group wait` `10s`, `Group interval` `30s`, `Repeat interval` `1m`) → **Save policy**.
3. **Alert rule (`Alerting → Alert rules`):** Click **`+ New alert rule`** → **1. Enter alert rule name:** `HighServerCPU`:
   - **2. Define query and alert condition:**
     - **A (Prometheus):** Switch to **`Code`**, enter `server_cpu_usage_percent`, click **`Run queries`**
     - **B (`Reduce`):** `Input` `A`, `Function` `Last`, `Mode` `Strict` *(optional if Query A uses `Type: Instant` — Grafana shows an informative warning; required when Query A uses `Range`)*
     - **C (`Threshold · Alert condition`):** `Input` `B`, **`Is above`** `80`
   - **3. Set evaluation behavior:** **Folder** `Ops Alerts` (`+ New folder`), **Evaluation group** `cpu-checks` (`10s`), **Pending period** `30s`, **No data** `No Data`, **Execution error** `Error`
   - **4. Configure labels and notifications:** **Labels** `team = ops`, `severity = critical`; select **`Use notification policy`**
   - **5. Configure notification message:** **`Summary (optional)`**: `High CPU on {{ $labels.host }} ({{ printf "%.1f" $values.B.Value }}%)`
   - Click **`Save rule and exit`**.
4. **Silences & Export:**
   - **Pause maintenance noise:** `Alerting → Silences` → **`Create silence`** → add matcher (e.g., `host = web-01`), set **Duration**, **Comment**, **Created By** → **`Save silence`**. *(Use the **`Mute Timings`** tab under Notification policies for recurring schedules.)*
   - **Export as GitOps YAML:** On `HighServerCPU`, click **`More` → `Export` → `With modifications` → `Export` → `YAML` (`Copy code` or `Download`)**.
5. **Trigger a spike & recover:**

```bash
# Pin web-01 CPU to 92% (db-01 stays healthy at ~34%):
python trigger.py --mode spike

# Wait ~40-60s, inspect http://127.0.0.1:3000/alerting/list and http://127.0.0.1:5001/alerts
# Reset both hosts back to healthy baseline:
python trigger.py --mode recover
```

Run unit tests inside the container:

```bash
docker compose exec server-sim python -m unittest -v test_app.py
```

## Teardown

```bash
docker compose down      # keep prometheus-data
docker compose down -v   # remove containers and volume
```
