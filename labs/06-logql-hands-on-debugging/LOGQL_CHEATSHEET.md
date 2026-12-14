# LogQL Hands-On Cheatsheet (Lab 06)

Every query below runs against the Lab 06 `orders-api` stream inside **Grafana Explore** (`http://localhost:3000` -> **Explore** -> **Loki**).

## 1. Stream Selectors (Indexed Labels — Always Filter First)

```logql
{service="orders-api"}
{service="orders-api", level="ERROR"}
{service="orders-api", level=~"WARNING|ERROR"}
```

## 2. Line Filters (Fast Raw Text Scan Before JSON Parsing)

| Operator | Meaning | Example |
|---|---|---|
| `\|=` | Line contains substring | `{service="orders-api"} \|= "Payment"` |
| `!=` | Line does not contain substring | `{service="orders-api"} != "Health check passed"` |
| `\|~` | Regex match | `{service="orders-api"} \|~ "stripe\|adyen"` |
| `!~` | Regex exclude | `{service="orders-api"} !~ "/health\|/orders"` |

## 3. JSON Parser & Label Filters (`\| json`)

```logql
# Parse all JSON keys into query-time labels
{service="orders-api"} | json

# Filter by parsed numeric HTTP status and latency
{service="orders-api"} | json | status >= 500
{service="orders-api"} | json | latency_ms > 250

# Find failures for a specific payment provider and format output cleanly
{service="orders-api", level="ERROR"} | json | provider="stripe" | line_format "{{.route}} {{.status}} {{.error_code}} ({{.latency_ms}}ms)"
```

## 4. Logs-to-Metrics Queries (Graph Rates & Latency from Logs)

```logql
# Log rate per second grouped by level
sum by (level) (rate({service="orders-api"}[$__interval]))

# Error rate broken down by parsed error_code
sum by (error_code) (rate({service="orders-api", level="ERROR"} | json | error_code != "" [$__interval]))

# Error ratio (fraction of logs that are ERROR)
sum(rate({service="orders-api", level="ERROR"}[$__interval])) / sum(rate({service="orders-api"}[$__interval]))

# Total 5xx responses in the last 15 minutes
sum(count_over_time({service="orders-api"} | json | status >= 500 [15m]))

# p95 payment latency extracted from JSON logs
quantile_over_time(0.95, {service="orders-api"} | json | route="/payments" | unwrap latency_ms | __error__="" [$__interval]) by (provider)
```
