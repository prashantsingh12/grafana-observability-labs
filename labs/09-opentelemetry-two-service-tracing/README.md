# Lab 09: OpenTelemetry Two-Service Tracing with Grafana Tempo

Instrument two Python FastAPI services (`orders-gateway` and `inventory-worker`) with OpenTelemetry, propagate W3C `traceparent` headers over HTTP, export spans via OTLP/HTTP (`:4318`) to **Grafana Tempo**, and inspect full distributed trace waterfalls in **Grafana**.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`, uses standard library only)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/09-opentelemetry-two-service-tracing
docker compose up --build
```

In a second terminal, generate mixed normal, slow, and error requests:

```bash
python traffic.py --count 15 --mode mixed
```

## Expected Output

Each successful line confirms both services share the exact same 32-hex-character `trace_id` via the W3C `traceparent` header:

```text
[01] normal HTTP 200 ord-1001 trace_id=4bf92f3577b34da6a3ce929d0e0e4736 (MATCH) traceparent=00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
[05] slow   HTTP 200 ord-1005 trace_id=7a12bc91d4ef4810a8b7c6d5e4f3a210 (MATCH) traceparent=00-7a12bc91d4ef4810a8b7c6d5e4f3a210-91a2b3c4d5e6f708-01
[07] error  HTTP 502 ord-1007 trace_id=c9e8d7f6a5b4c3d2e1f09876543210ab detail={'error': 'downstream inventory worker failed', ...}
```

## Verify in Grafana & Tempo

- **Provisioned Tracing Dashboard:** `http://localhost:3000/d/lab09-otel-tracing` (anonymous Admin enabled for local lab only)
- **Grafana Explore (Tempo):** `http://localhost:3000/explore` -> select **Tempo** (`uid: tempo`) -> query `{ duration > 500ms }` or `{ status = error }`
- **Tempo Health Endpoint:** `http://localhost:3200/ready`
- **Orders Gateway Health:** `http://localhost:8000/health`
- **Inventory Worker Health:** `http://localhost:8001/health`

Click any **Trace ID** in the dashboard table to inspect the multi-service waterfall (`orders-gateway` -> `validate_order` -> `HTTP POST /reserve` -> `inventory-worker` -> `check_stock` -> `reserve_inventory`).

## Teardown

```bash
docker compose down -v
```
