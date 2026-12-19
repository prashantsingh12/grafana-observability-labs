# Lab 10: Grafana Tempo & TraceQL — Finding Slow Database Spans

Query **Grafana Tempo** using **TraceQL** across two FastAPI services (`store-gateway` and `catalog-service`) backed by **SQLite** auto-instrumented with OpenTelemetry (`opentelemetry-instrumentation-sqlite3`). Compare a fast `JOIN`, a slow ~400 ms table scan, and a 13-query **N+1 storm** inside one provisioned Grafana dashboard.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`, uses standard library only)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/10-grafana-tempo-traceql
docker compose up --build
```

In a second terminal, generate mixed `fast`, `slow`, and `nplus1` traffic:

```bash
python traffic.py --count 15 --mode mixed
```

## Expected Output

```text
[01] fast   HTTP 200 queries= 1 trace_id=a1b2c3... (MATCH) traceparent=00-a1b2c3...-01
[04] slow   HTTP 200 queries= 1 trace_id=d4e5f6... (MATCH) traceparent=00-d4e5f6...-01
[05] nplus1 HTTP 200 queries=13 trace_id=7890ab... (MATCH) traceparent=00-7890ab...-01
```

## Verify in Grafana & Tempo

- **Provisioned TraceQL Dashboard:** `http://localhost:3000/d/lab10-tempo-traceql` (anonymous Admin enabled for local lab only)
- **Grafana Explore (Tempo):** `http://localhost:3000/explore` -> select **Tempo** (`uid: tempo`)
- **Tempo Health Endpoint:** `http://localhost:3200/ready`

### Copy-Paste TraceQL Queries

```traceql
# 1. Slow SQLite spans (> 250ms)
{ span.db.system = "sqlite" && duration > 250ms }

# 2. N+1 query storms (more than 5 SQLite spans in a single trace)
{ span.db.system = "sqlite" } | count() > 5

# 3. End-to-end path: store-gateway calling a slow SQLite span
{ resource.service.name = "store-gateway" } >> { span.db.system = "sqlite" && duration > 250ms }
```

## Teardown

```bash
docker compose down -v
```
