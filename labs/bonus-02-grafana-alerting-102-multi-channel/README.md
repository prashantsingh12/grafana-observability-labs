# Bonus Lab 2: Grafana Alerting 102 — Email, Slack & Discord, Templates & Troubleshooting

Send **one** Grafana 13.4.1 alert simultaneously to **Email (Mailpit local SMTP inbox)**, **Discord**, and **Slack** using **`Continue matching subsequent sibling nodes`**, tag hosts like **SolarWinds Custom Properties** (`location`, `team`), render dynamic **Go notification templates**, and practice diagnosing delivery failures—with **zero external accounts or paid keys**.

> **Local-only sandbox security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false`, never commit real Slack/Discord webhook URLs or SMTP passwords, and mask webhook URLs (including inside error tooltips) before sharing screenshots.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (`trigger.py` and `channels/test_app.py` use stdlib only; host-side `app/test_app.py` requires `fastapi` and `prometheus_client`, or run inside the container below)
- Free local ports: `3000`, `5001`, `8000`, `8025`, `9090`

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/bonus-02-grafana-alerting-102-multi-channel
docker compose up --build
```

> **Port already in use?** Override host ports without editing `docker-compose.yml`:
> - **Bash / macOS / Linux:**
>   `GRAFANA_PORT=13000 APP_PORT=18000 PROMETHEUS_PORT=19090 CHANNELS_PORT=15001 MAILPIT_PORT=18025 docker compose up --build`
> - **Windows PowerShell:**
>   `$env:GRAFANA_PORT=13000; $env:APP_PORT=18000; $env:PROMETHEUS_PORT=19090; $env:CHANNELS_PORT=15001; $env:MAILPIT_PORT=18025; docker compose up --build`
> - **Windows Command Prompt (`cmd.exe`):**
>   `set "GRAFANA_PORT=13000" && set "APP_PORT=18000" && set "PROMETHEUS_PORT=19090" && set "CHANNELS_PORT=15001" && set "MAILPIT_PORT=18025" && docker compose up --build`
>
> When overriding ports, use those overridden ports in **all** browser/readiness URLs and pass `--base-url http://127.0.0.1:18000 --channels-url http://127.0.0.1:15001 --mailpit-url http://127.0.0.1:18025` to `trigger.py`.

In a **second terminal** (`cd grafana-observability-labs/labs/bonus-02-grafana-alerting-102-multi-channel`), verify all 5 services are ready *(use `curl.exe` on Windows PowerShell 5.1)*:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:9090/-/ready
curl -s http://127.0.0.1:5001/health
curl -s http://127.0.0.1:8025/api/v1/info
curl -s http://127.0.0.1:3000/api/health
curl -s "http://127.0.0.1:9090/api/v1/query?query=server_memory_usage_percent"
```

Open:
- **Grafana Dashboard:** `http://127.0.0.1:3000`
- **Sibling Notification Policies:** `http://127.0.0.1:3000/alerting/routes`
- **Mailpit Email Inbox:** `http://127.0.0.1:8025`
- **Discord & Slack Webhook Log:** `http://127.0.0.1:5001/events`

## Trigger Spike (`93.40%`), Verify All 3 Channels & Recover (`84.19%`)

```bash
# 1. Simulate high memory on web-mumbai-01 (location=mumbai, team=ops)
python trigger.py --mode spike

# 2. Wait ~40-60s and confirm Email + Discord + Slack all received FIRING
python trigger.py --mode status

# 3. Drop web-mumbai-01 to 84.19% (just below 85% threshold), then poll until RESOLVED arrives (~50s+)
python trigger.py --mode recover
python trigger.py --mode status
```

Optional error-tooltip lab: point a test contact point at `http://channels:5001/broken` (returns HTTP `503`). Clicking **Test** triggers an **immediate test error dialog/toast** showing the HTTP `503`. To inspect the persistent red **`Last delivery attempt failed`** tooltip on the **Contact points** page, route a firing alert policy to that contact point so a real notification delivery fails.

Run unit tests inside the containers:

```bash
docker compose exec server-sim python -m unittest -v test_app.py
docker compose exec channels python -m unittest -v test_app.py
```

## Teardown

```bash
docker compose down      # keep prometheus-data
docker compose down -v   # remove containers and volume
```
