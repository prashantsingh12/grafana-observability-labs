# Lab 01: Observability 101 — Expose Your First Prometheus `/metrics` Endpoint

In this lab, you run a small Python FastAPI service (`app.py`) alongside Prometheus so you can see **Counters**, **Gauges**, and **Histograms** update live.

## Files in This Lab

- `app.py` — FastAPI app exposing `/health`, `/orders`, `/error`, and `/metrics`
- `prometheus.yml` — Tells Prometheus to scrape `app:8000/metrics` every 5 seconds
- `docker-compose.yml` — Starts both the Python app and Prometheus together
- `traffic.py` — Sends realistic sample traffic so metrics move immediately

## Step 1: Start the Stack

```bash
docker compose up --build
```

Verify the app is up by opening `http://localhost:8000/metrics` in your browser.

## Step 2: Generate Sample Traffic

In a second terminal inside this folder:

```bash
python traffic.py
```

*(Pass `--count 0` to keep sending traffic continuously while you explore.)*

## Step 3: Query Metrics in Prometheus

Open `http://localhost:9090` -> **Graph** and try these starter queries:

1. **Check if Prometheus can reach your app (`1` = up, `0` = down):**
   ```promql
   up
   ```
2. **Requests per second by route and status:**
   ```promql
   rate(http_requests_total[1m])
   ```
3. **Active `/orders` requests currently running:**
   ```promql
   orders_in_flight
   ```
4. **95th percentile (p95) `/orders` latency in seconds:**
   ```promql
   histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[1m])) by (le))
   ```

## Step 4: Clean Up

```bash
docker compose down
```
