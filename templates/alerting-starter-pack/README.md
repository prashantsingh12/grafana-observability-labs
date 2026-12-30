# Grafana 13.4 Starter Alerting Template Pack

Reusable **Grafana Unified Alerting** provisioning templates covering **CPU, Memory, Disk, Response Time (p95), HTTP 5xx Errors, and Exporter Scrape Failures**—so you can apply the same rule across multiple monitored hosts.

> **Important:** This starter template pack is intended for your **own monitoring environment** (`windows_exporter`, `node_exporter`, or instrumented APIs)—**not** Bonus Lab 1's simulated `server_sim` sandbox. Connect Prometheus to the matching exporters first; otherwise Grafana will report `No Data`.

> **No hardcoded secrets:** `contact-points.yml` reads `$ALERT_EMAIL` (and optional `$SLACK_WEBHOOK_URL` / `$TEAMS_WEBHOOK_URL` / `$ALERT_WEBHOOK_URL`) from environment variables.

## Included Alert Rules (10 Rules Across 3 Packs)

| File | Rule Title | Threshold | Pending (`for`) | Severity | Metric Source |
| --- | --- | --- | --- | --- | --- |
| `rules-windows.yml` | `WindowsHighCPU` | `> 85%` | `5m` | `warning` | `windows_exporter` v0.31+ |
| `rules-windows.yml` | `WindowsHighMemory` | `> 85%` | `5m` | `warning` | `windows_exporter` v0.31+ |
| `rules-windows.yml` | `WindowsDiskSpaceHigh` | `> 80%` | `10m` | `critical` | `windows_exporter` v0.31+ |
| `rules-windows.yml` | `WindowsHostDown` | `up < 1` | `2m` | `critical` | Prometheus scrape |
| `rules-linux.yml` | `LinuxHighCPU` | `> 85%` | `5m` | `warning` | `node_exporter` |
| `rules-linux.yml` | `LinuxHighMemory` | `> 85%` | `5m` | `warning` | `node_exporter` |
| `rules-linux.yml` | `LinuxDiskSpaceHigh` | `> 80%` | `10m` | `critical` | `node_exporter` |
| `rules-linux.yml` | `LinuxHostDown` | `up < 1` | `2m` | `critical` | Prometheus scrape |
| `rules-api-latency-errors.yml` | `APIHighResponseTimeP95` | `> 1.0s` | `5m` | `warning` | `http_request_duration_seconds_bucket` |
| `rules-api-latency-errors.yml` | `APIHigh5xxErrorRate` | `> 5%` | `3m` | `critical` | `http_requests_total` |

Companion files:
- **`contact-points.yml`** — Reusable email contact point (`$ALERT_EMAIL`) + ready-to-uncomment Slack, Teams, and Webhook blocks.
- **`policies.yml`** — Routes `critical` alerts faster (`15s` wait, `1h` repeat) and `warning` alerts calmly (`1m` wait, `4h` repeat).
- **`templates.yml`** — Shared `ops.title` and `ops.message` Go notification format reused by all alerts.

> **⚠️ Important before installing `policies.yml`:** Grafana provisions the **entire notification policy tree** as one resource. Dropping `policies.yml` into an **existing** Grafana instance replaces your current routing (and sends unmatched alerts to `ops-email`). Use it directly only on a **fresh** Grafana—on existing installs, export your current policies and merge the example routes first!
>
> **File dependencies:**
> - `policies.yml` requires `ops-email` from `contact-points.yml`.
> - `contact-points.yml` references `ops.title` and `ops.message` from `templates.yml`.
> - Email delivery requires `ALERT_EMAIL` and working SMTP settings (`GF_SMTP_*`).

## Key Starting Points to Customize

1. **Prometheus `datasourceUid`:** In Grafana 13.4, open **Connections → Data sources → Prometheus**. Look at the browser URL (`/connections/datasources/edit/<UID>`). If `<UID>` is not `prometheus`, replace `datasourceUid: prometheus` in your chosen `rules-*.yml` file(s).
2. **Scrape `job="..."` & API status labels:** Match the `job_name` in your `prometheus.yml` (defaults: `windows_host` and `node_exporter`). For `rules-api-latency-errors.yml`, verify whether your app labels HTTP codes as `status`, `code`, or `status_code`!
3. **Thresholds, pending windows & routing:** Adjust `params` (e.g., `85` → `90`), `for:` durations (e.g., `5m` → `10m`), SMTP/recipient settings, and routing policies for your environment.

## How to Install (Copy Only the Files You Need)

### Option A — Docker Compose Grafana
The following configuration is a **snippet to merge into your existing Grafana Docker Compose service**. It assumes Grafana is already connected to a working Prometheus datasource and that Prometheus is scraping the required exporters.

Create a local `./alerting/` folder, copy only the YAML files you want into it, and export `GMAIL_APP_PASSWORD` (or place it in a `.gitignore`d `.env` file). Note that Gmail App Passwords require **Google 2-Step Verification**. If you enable optional Slack, Teams, or Webhook blocks in `contact-points.yml`, add `SLACK_WEBHOOK_URL`, `TEAMS_WEBHOOK_URL`, or `ALERT_WEBHOOK_URL` under `environment:` too:

```yaml
services:
  grafana:
    image: grafana/grafana:13.4.1
    environment:
      ALERT_EMAIL: ops@example.com
      GF_SMTP_ENABLED: "true"
      GF_SMTP_HOST: smtp.gmail.com:587
      GF_SMTP_USER: your-sender@gmail.com
      GF_SMTP_PASSWORD: ${GMAIL_APP_PASSWORD:?Set GMAIL_APP_PASSWORD first}
      GF_SMTP_FROM_ADDRESS: your-sender@gmail.com
    volumes:
      - ./alerting:/etc/grafana/provisioning/alerting:ro
```

### Option B — Native Windows / Linux Grafana Install
1. Copy your chosen YAML files into Grafana's `conf/provisioning/alerting/` folder (e.g., `C:\Program Files\GrafanaLabs\grafana\conf\provisioning\alerting\` on Windows or `/etc/grafana/provisioning/alerting/` on Linux).
2. Set `ALERT_EMAIL` (and `[smtp]` in `custom.ini` if sending email). *(Note on Windows: setting `$env:ALERT_EMAIL` in an interactive PowerShell window does not pass to an independently running Windows Service—set it at the system/service environment level or in Grafana's config.)*
3. Restart Grafana.

> **Good to know:** Provisioned rules appear **read-only (locked)** inside the Grafana UI so no one accidentally overrides Git. To change a threshold, edit the YAML file and restart Grafana (or re-deploy). If you prefer editing in the UI instead, keep only `templates.yml` / `contact-points.yml` provisioned—or use `More → Export` in the UI to build your YAML!

## Production Reminders

- **Always use `noDataState: NoData`** (never `OK`) so missing telemetry stays visible.
- **Interval multiples:** Under Grafana's default `min_interval = 10s`, keep group `interval:` values as multiples of `10s` (`1m` is safe everywhere).
- **`windows_exporter` compatibility note:** These rules use `windows_memory_physical_*` metrics (available in `windows_exporter` v0.31 and some earlier releases such as v0.30). If queries return `No Data`, inspect your exporter's `/metrics` endpoint before changing metric names or enabling legacy collectors.
