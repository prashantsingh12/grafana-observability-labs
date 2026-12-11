# PromQL Essentials Cheat-Sheet (Lab 03)

Use these queries in the **Prometheus UI** (`http://localhost:9090`) or inside **Grafana Explore** (`http://localhost:3000/explore`).

> **Note on range windows:** In Prometheus's native UI, use `[1m]` or `[5m]` (`>= 4x` the `15s` scrape interval). In Grafana panels, use `[$__rate_interval]` so dashboards adapt automatically across environments.

## 1. Instant Vector vs. Range Vector

| Type | Example | What It Returns |
|---|---|---|
| **Instant vector** | `http_requests_total{route="/checkout"}` | Latest scraped sample value per matching time series |
| **Range vector** | `http_requests_total{route="/checkout"}[1m]` | All raw samples from the last 1 minute (must be wrapped in `rate()`, `increase()`, etc.) |

## 2. Traffic Rate & Grouping (`rate()` + `sum by`)

- **Requests per second per route:**
  ```promql
  sum by (route) (rate(http_requests_total[1m]))
  ```
- **Requests per second by route and status code:**
  ```promql
  sum by (route, status) (rate(http_requests_total[1m]))
  ```
- **Total requests in the last 5 minutes (`increase()`):**
  ```promql
  sum by (route) (increase(http_requests_total[5m]))
  ```

## 3. Error Rate (%) Without Divide-by-Zero `NaN`

```promql
100 * sum by (route) (rate(http_requests_total{status=~"5.."}[1m]))
/ clamp_min(sum by (route) (rate(http_requests_total[1m])), 0.001)
```

## 4. Tail Latency Percentiles (`histogram_quantile()`)

- **p95 latency across the entire API:**
  ```promql
  histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[1m])))
  ```
- **p95 latency per route (always keep `le` in `sum by`!):**
  ```promql
  histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket[1m])))
  ```
- **p50 (median) latency per route:**
  ```promql
  histogram_quantile(0.50, sum by (le, route) (rate(http_request_duration_seconds_bucket[1m])))
  ```
