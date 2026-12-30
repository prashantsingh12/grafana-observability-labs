# Bonus Lab 1: Grafana Alerting 101 — A Click-by-Click UI Guide

Coming from **SolarWinds or classic infrastructure monitoring**, setting up your first alert in Grafana can feel confusing because Grafana splits **one SolarWinds alert form** into **four separate building blocks**.

This lab gives you a **Grafana 13.4.1 Alerting sandbox with editable alert rules** (no alert rules created in advance) with two simulated servers (`web-01` and `db-01`) and a local webhook receiver so you can click through every screen yourself, **simulate high CPU usage**, watch a real multi-dimensional alert fire, receive `Test` / `FIRING` / `RESOLVED` webhooks, and learn how to pause maintenance noise with **Silences** and **Time intervals**.

> **Local-only sandbox security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` and enforce TLS/RBAC in production.

## SolarWinds / Classic Monitoring to Grafana Mapping

| Classic Monitoring (SolarWinds) | Grafana Unified Alerting | What It Does |
| --- | --- | --- |
| Alert Action (Email / Webhook) | **Contact point** | *Where* notifications are sent |
| Action Routing / Trigger Rules | **Notification policy** | *Which* alerts go to which Contact Point (matched by labels) |
| Trigger Condition + Reset | **Alert rule (`A → C`)** | *When* a metric/log crosses a threshold |
| Mute alerts during maintenance | **Silence** (one-time) or **Time interval** (recurring) | Pause notifications while evaluation continues |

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

> **Port already in use?** Run `docker compose down` first if an earlier failed start left a container behind, then override host ports without editing `docker-compose.yml`:
> - **Bash / macOS / Linux:**
>   `GRAFANA_PORT=13000 APP_PORT=18000 PROMETHEUS_PORT=19090 WEBHOOK_PORT=15001 docker compose up --build`
> - **Windows PowerShell:**
>   `$env:GRAFANA_PORT=13000; $env:APP_PORT=18000; $env:PROMETHEUS_PORT=19090; $env:WEBHOOK_PORT=15001; docker compose up --build`
> - **Windows Command Prompt (`cmd.exe`):**
>   `set "GRAFANA_PORT=13000" && set "APP_PORT=18000" && set "PROMETHEUS_PORT=19090" && set "WEBHOOK_PORT=15001" && docker compose up --build`
>
> When overriding ports, use those overridden host ports in **all** browser and readiness URLs below, and pass `--base-url http://127.0.0.1:18000 --webhook-url http://127.0.0.1:15001` to `trigger.py`. *(The internal Docker webhook URL inside Grafana stays `http://webhook:5001/alerts`.)*

In a **second terminal** (`cd grafana-observability-labs/labs/bonus-01-grafana-alerting-101-ui-guide`), verify **every** endpoint is ready and confirm Prometheus has scraped `up == "1"` *(use `curl.exe` on Windows PowerShell 5.1)*:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:9090/-/ready
curl -s http://127.0.0.1:5001/health
curl -s http://127.0.0.1:3000/api/health
curl -s "http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22server_sim%22%7D"
```

Open **`http://127.0.0.1:3000`** to view the starter **Server Health Sandbox** dashboard (`web-01` and `db-01`), or **`http://127.0.0.1:3000/alerting`** for the Alerting home screen.

## Click-by-Click UI Checklist (Grafana 13.4.1)

0. **Alerting home (`http://127.0.0.1:3000/alerting`):** Use the 3 free OSS cards (**Alert rules**, **Contact points**, **Notification policies**) or expand **Alerting** in the left sidebar (`Alert rules`, `Notification configuration`, `Silences`, `Active notifications`, `Settings`). *(On some editions, optional orange `Cloud` promo cards appear below—you can ignore them.)*
1. **Contact point (`Alerting → Notification configuration → Contact points`):** Click **`+ New contact point`** → **Name** `Ops-Webhook`, **Integration** `Webhook`, **URL** `http://webhook:5001/alerts` → click **Test** → **Send test notification** *(verify HTTP 200)* → **Save contact point**. *(Before Step 2, Grafana shows an `Unused` badge—indicating no policy or rule references it yet.)*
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
4. **Trigger simulated CPU spike, verify `FIRING`, then recover & verify `RESOLVED`:**
   ```bash
   # Pin web-01 simulated CPU gauge to 92% (db-01 stays healthy at ~34%):
   python trigger.py --mode spike

   # Wait ~40-60s and confirm the first FIRING webhook BEFORE recovering:
   python trigger.py --mode status
   # (Optional: leave the spike running ~3-4 min to observe repeat notifications.)

   # Reset both hosts back to healthy baseline, then poll --mode status until RESOLVED arrives (~50s+):
   python trigger.py --mode recover
   python trigger.py --mode status
   ```
5. **Silences & Time intervals (after testing Step 4!):**
   - **One-time Silence:** `Alerting → Silences` → **`Create silence`** → **`Matching labels *`** (e.g., `host = web-01`), **Duration**, **Comment \***, **Created By \*** → check **`Affected alert instances`** → **`Save silence`**. *Note:* Evaluation keeps running while notifications are muted. **Expire** the silence on `/alerting/silences` before re-testing `FIRING` webhooks!
   - **Recurring maintenance (Time intervals):** Open `Notification configuration → Time intervals`, create an interval (e.g., Sunday `02:00–04:00`) with the intended **timezone**, edit the `team = ops` route, attach it under **Mute timings** *(not Active timings, which does the opposite!)*, and save.
6. **Export YAML before teardown:** On `HighServerCPU`, click **`More` → `Export` → `With modifications` → `Export` → `YAML`** *(official docs also call this `Modify Export`)*. Note that exporting a rule group does **not** automatically export Contact points (`Export all` separately) or Notification policies—export your work before `docker compose down`, because this sandbox does not mount a persistent Grafana volume.
   - **Reusable Starter Alerting Template Pack:** Skip writing YAML from scratch with our reusable templates in **[templates/alerting-starter-pack](../../templates/alerting-starter-pack)** covering **CPU, Memory, Disk, Response Time (p95), HTTP 5xx, and Exporter Scrape Failures** across Windows (`windows_exporter`), Linux (`node_exporter`), and APIs—plus contact points, policies, and message templates. *(Important: this pack is for your own monitoring environment, not Bonus Lab 1's `server_sim` sandbox—otherwise Grafana shows `No Data`. Also, `policies.yml` replaces Grafana's entire notification policy tree: use directly only on a fresh Grafana, or export and merge on existing installs.)*
   - **Sending real emails (Gmail / SMTP):** Configure `GF_SMTP_ENABLED=true`, `GF_SMTP_HOST=smtp.gmail.com:587`, `GF_SMTP_USER`, `GF_SMTP_FROM_ADDRESS`, and a **Gmail App Password** (requires **Google 2-Step Verification**) in `GF_SMTP_PASSWORD` (never your main password or committed in Git). In Docker Compose, changed env vars require recreating the container (`docker compose up -d`, not just `docker compose restart`—export UI work first since Grafana storage is ephemeral here), then click **`Test`** on your Email Contact point.

Run unit tests inside the container:

```bash
docker compose exec server-sim python -m unittest -v test_app.py
```

## Teardown

```bash
docker compose down      # keep prometheus-data (Grafana UI state is ephemeral here)
docker compose down -v   # remove containers and volume
```
