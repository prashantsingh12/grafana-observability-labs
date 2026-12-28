# Bonus Lab 1: Grafana Alerting 101 — A Click-by-Click UI Guide

Coming from **SolarWinds or classic infrastructure monitoring**, setting up your first alert in Grafana can feel confusing because Grafana splits **one SolarWinds alert form** into **four separate building blocks**.

This lab gives you a **completely unlocked Grafana 13.4.1 Alerting sandbox** (zero pre-provisioned alert YAML) with two simulated servers (`web-01` and `db-01`) and a local webhook receiver so you can click through every screen yourself, watch a real multi-dimensional alert fire, receive `Test` / `FIRING` / `RESOLVED` webhooks, and learn how to pause maintenance noise with **Silences** and **Time intervals**.

> **Local-only sandbox security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and enforce TLS/RBAC in production.

## SolarWinds / Classic Monitoring to Grafana Mapping

| Classic Monitoring (SolarWinds) | Grafana Unified Alerting | What It Does |
| --- | --- | --- |
| Alert Action (Email / Webhook) | **Contact point** | *Where* notifications are sent |
| Action Routing / Trigger Rules | **Notification policy** | *Which* alerts go to which Contact Point (matched by labels) |
| Trigger Condition + Reset | **Alert rule (`A → C`)** | *When* a metric/log crosses a threshold |
| Unmanage / Mute Node | **Silence** (or **Time interval**) | Pause notifications during maintenance |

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

> **Port already in use?** Override host ports without editing `docker-compose.yml`:
> - **Bash / macOS / Linux:**
>   `GRAFANA_PORT=13000 APP_PORT=18000 PROMETHEUS_PORT=19090 WEBHOOK_PORT=15001 docker compose up --build`
> - **Windows PowerShell:**
>   `$env:GRAFANA_PORT=13000; $env:APP_PORT=18000; $env:PROMETHEUS_PORT=19090; $env:WEBHOOK_PORT=15001; docker compose up --build`
>
> When overriding ports, pass `--base-url http://127.0.0.1:18000 --webhook-url http://127.0.0.1:15001` to `trigger.py`.

In a **second terminal**, verify endpoint readiness and confirm Prometheus has scraped `up == "1"`:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:9090/-/ready
curl -s http://127.0.0.1:5001/health
curl -s "http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22server_sim%22%7D"
```

Open **`http://127.0.0.1:3000`** to view the starter **Server Health Sandbox** dashboard (`web-01` and `db-01`), or **`http://127.0.0.1:3000/alerting`** for the Alerting home screen.

## Click-by-Click UI Checklist (Grafana 13.4.1)

0. **Alerting home (`http://127.0.0.1:3000/alerting`):** Use the 3 free OSS cards (**Alert rules**, **Contact points**, **Notification policies**) or expand **Alerting** in the left sidebar (`Alert rules`, `Notification configuration`, `Silences`, `Active notifications`, `Settings`). *(On some editions, optional orange `Cloud` promo cards appear below—you can ignore them.)*
1. **Contact point (`Alerting → Notification configuration → Contact points`):** Click **`+ New contact point`** → **Name** `Ops-Webhook`, **Integration** `Webhook`, **URL** `http://webhook:5001/alerts` → click **Test** → **Send test notification** *(verify HTTP 200)* → **Save contact point**. *(Before Step 2, Grafana shows an `Unused` badge—a helpful reminder!)*
2. **Notification policy (`Notification policies` tab):** Under **Default policy**, click **`+ Add route`** → **Matching labels**: `team` `=` `ops`, **Contact point** `Ops-Webhook`, toggle **Override general timings** (`Group wait` `10s`, `Group interval` `30s`, `Repeat interval` `1m`) → click **`Add route`**.
3. **Alert rule (`Alerting → Alert rules`):** Click **`+ New alert rule`** (Grafana 13.4's **6-section editor**):
   - **1. Enter alert rule name:** `HighServerCPU`
   - **2. Define query and alert condition:**
     - **Query `A` (Prometheus, `Code` + `Type: Instant`):** `server_cpu_usage_percent` → **`Run queries`** *(no `Reduce` needed on `Instant` queries!)*
     - **Alert condition:** **`Is above`** `80` *(toggle `Advanced options` ON to view Expression `C Threshold · Input A` + **`Custom recovery threshold`**)*
   - **3. Add folder and labels:** **Folder** `Ops Alerts` (`+ New folder`), **Labels** `team = ops`, `severity = critical`
   - **4. Set evaluation behavior:** **Evaluation group** `cpu-checks` (`10s`), **Pending period** `30s`, **No data** `No Data`, **Execution error** `Error`
   - **5. Configure notifications:** Toggle **`Advanced options`** ON to route via the default notification policy tree (click **`Preview routing`** to confirm `Ops-Webhook`!)
   - **6. Configure notification message:** **`Summary (optional)`**: `High CPU on {{ $labels.host }} ({{ printf "%.1f" $values.A.Value }}%)`
   - Click **`Save`**.
4. **Silences & Export:**
   - **Pause maintenance noise:** `Alerting → Silences` → **`Create silence`** → **`Matching labels *`** (e.g., `host = web-01`), **Duration**, **Comment \***, **Created By \*** → check **`Affected alert instances`** → **`Save silence`**. *(Use the **`Time intervals`** tab under `Notification configuration` for recurring schedules.)*
   - **Export as GitOps YAML:** On `HighServerCPU`, click **`More` → `Export` → `With modifications` → `Export` → `YAML` (`Copy code` or `Download`)**.
5. **Trigger a spike & recover:**

```bash
# Pin web-01 CPU to 92% (db-01 stays healthy at ~34%):
python trigger.py --mode spike

# Wait ~40-60s, open HighServerCPU -> Instances tab, and inspect http://127.0.0.1:5001/alerts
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
