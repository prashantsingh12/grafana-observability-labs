# Lab 12: Grafana Alloy Unified Pipeline for Metrics, Logs & Traces

Route **metrics**, **JSON logs**, and **OTLP traces** through a single **Grafana Alloy** collector (`config.alloy`) with **Prometheus `remote_write`** (preserving OpenMetrics exemplars), bounded **Loki** label extraction, and **tail sampling** (`100%` of errors and slow traces `>= 500ms`, `10%` of fast healthy traffic) before batching into **Grafana Tempo**.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (for `traffic.py`, uses standard library only)

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/12-grafana-alloy-unified-collector
docker compose up --build
```

In a second terminal, send 30 mixed requests (`24` normal, `3` slow, `3` error):

```bash
python traffic.py --count 30 --mode mixed
```

## Expected Output

```text
Summary sent: normal=24, slow=3, error=3 (total=30)
Expected in Tempo after ~6s (decision_wait=5s):
  - ERROR traces kept:  ~100% (3 of 3)
  - Slow traces kept:   ~100% (3 of 3)
  - Normal traces kept: ~10%  (~2 of 24)
```

## Verify in Alloy & Grafana

Wait ~6 seconds (`decision_wait = "5s"` in `config.alloy`), then open:

- **Grafana Alloy Component Graph:** `http://localhost:12345` (all 3 pipelines live & healthy)
- **Grafana Unified Dashboard:** `http://localhost:3000/d/lab12-alloy-unified` (anonymous Admin enabled for local lab only)
- **Prometheus UI:** `http://localhost:9090` (metrics arrive via Alloy `remote_write`, `--web.enable-remote-write-receiver`)
- **Tempo Health:** `http://localhost:3200/ready`
- **Loki Health:** `http://localhost:3100/ready`

## Teardown

```bash
docker compose down -v
```
