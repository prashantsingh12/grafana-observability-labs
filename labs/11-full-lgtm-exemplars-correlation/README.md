# Lab 11: Full Grafana LGTM Stack + Exemplars Correlation

Run the full **LGTM** observability stack locally (**Loki**, **Grafana**, **Tempo**, and **Prometheus** — speaking the same PromQL + OpenMetrics Exemplars as Mimir) and jump seamlessly between **metrics → traces → logs → traces** using one shared `trace_id`.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`, uses standard library only)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/11-full-lgtm-exemplars-correlation
docker compose up --build
```

In a second terminal, generate mixed normal, slow, and failing payment requests:

```bash
python traffic.py --count 20 --mode mixed
```

## Expected Output

```text
[01] normal HTTP 200 pay-2001 latency=52.3ms trace_id=4bf92f3577b34da6a3ce929d0e0e4736
[05] slow   HTTP 200 pay-2005 latency=731.4ms trace_id=7a12bc91d4ef4810a8b7c6d5e4f3a210
[07] error  HTTP 502 pay-2007 trace_id=c9e8d7f6a5b4c3d2e1f09876543210ab detail={'error': 'payment gateway timeout', ...}

Sample OpenMetrics Exemplar lines from /metrics:
  payments_request_duration_seconds_bucket{le="1.0",route="/charge"} 3.0 # {trace_id="7a12bc91d4ef4810a8b7c6d5e4f3a210"} 0.7314 1734672000.12
```

## 3-Click Correlation Walkthrough in Grafana

Open **`http://localhost:3000/d/lab11-lgtm-exemplars`** (anonymous Admin enabled for local lab only):

1. **Metrics → Traces:** Hover over a diamond **Exemplar** dot on the **p95 Latency** chart and click **Open Trace in Tempo**.
2. **Traces → Logs:** Inside the Tempo trace waterfall, click **Logs for this span** (`tracesToLogsV2`) to jump to the matching JSON log lines in Loki.
3. **Logs → Traces:** Expand any line in **Payments JSON Logs** and click **View Trace in Tempo** (`derivedFields`).

### Service URLs

- **Grafana Dashboard:** `http://localhost:3000/d/lab11-lgtm-exemplars`
- **Prometheus UI (Exemplar Storage Enabled):** `http://localhost:9090`
- **Tempo Health:** `http://localhost:3200/ready`
- **Loki Health:** `http://localhost:3100/ready`
- **Alloy UI:** `http://localhost:12345`
- **App OpenMetrics Endpoint:** `http://localhost:8000/metrics`

## Teardown

```bash
docker compose down -v
```
