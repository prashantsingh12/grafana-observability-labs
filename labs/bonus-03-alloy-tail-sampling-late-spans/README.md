# Bonus Lab 3: When Tail Sampling Fails — Late-Arriving Error Spans in Grafana Alloy

Reproduce and verify all **6 tail-sampling outcomes** when one of 30 requests has a **delayed child `ERROR` span** — answering Corrigan Johnson's question on Part 12 using **Grafana Alloy `v1.10.2`**, **Tempo `2.7.1`**, **Prometheus `v3.2.1`**, and **Grafana `13.4.1`**.

> **Local-only sandbox security:** All published ports bind to `127.0.0.1`, and anonymous Admin in Grafana is strictly for local learning. Always set `GF_AUTH_ANONYMOUS_ENABLED=false` in production.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with `docker compose`)
- Python 3.10+ (stdlib only — zero `pip` installs needed for `trigger.py` or `test_trigger.py`)
- Free local ports: `3000`, `3200`, `9090`, `12345`, `4318–4322`

## Quickstart

```bash
git clone https://github.com/prashantsingh12/grafana-observability-labs.git
cd grafana-observability-labs/labs/bonus-03-alloy-tail-sampling-late-spans
docker compose up -d
```

> **Port already in use?** Override host ports without editing `docker-compose.yml`:
> - **Bash / macOS / Linux:**
>   `GRAFANA_PORT=13000 TEMPO_PORT=13200 PROMETHEUS_PORT=19090 ALLOY_PORT=22345 OTLP_BASELINE_PORT=14318 OTLP_NO_CACHE_PORT=14319 OTLP_WITH_CACHE_PORT=14320 OTLP_TUNED_PORT=14321 OTLP_EVICT_PORT=14322 docker compose up -d`
> - **Windows PowerShell:**
>   `$env:GRAFANA_PORT=13000; $env:TEMPO_PORT=13200; $env:PROMETHEUS_PORT=19090; $env:ALLOY_PORT=22345; $env:OTLP_BASELINE_PORT=14318; $env:OTLP_NO_CACHE_PORT=14319; $env:OTLP_WITH_CACHE_PORT=14320; $env:OTLP_TUNED_PORT=14321; $env:OTLP_EVICT_PORT=14322; docker compose up -d`
> - **Windows Command Prompt (`cmd.exe`):**
>   `set "GRAFANA_PORT=13000" && set "TEMPO_PORT=13200" && set "PROMETHEUS_PORT=19090" && set "ALLOY_PORT=22345" && set "OTLP_BASELINE_PORT=14318" && set "OTLP_NO_CACHE_PORT=14319" && set "OTLP_WITH_CACHE_PORT=14320" && set "OTLP_TUNED_PORT=14321" && set "OTLP_EVICT_PORT=14322" && docker compose up -d`
>
> Run `trigger.py` with the matching override flags:
> ```bash
> python trigger.py --scenario all --alloy-url http://127.0.0.1:22345 --tempo-url http://127.0.0.1:13200 --baseline-port 14318 --no-cache-port 14319 --with-cache-port 14320 --tuned-port 14321 --evict-port 14322
> ```

Verify all 4 services are ready *(use `curl.exe` on Windows PowerShell 5.1)*:

```bash
curl -s http://127.0.0.1:12345/-/ready
curl -s http://127.0.0.1:3200/ready
curl -s http://127.0.0.1:9090/-/ready
curl -s http://127.0.0.1:3000/api/health
```

## Run All 6 Deterministic Scenarios

```bash
python trigger.py --scenario all
```

Or run one scenario at a time (`on-time`, `late-resident`, `late-displaced`, `late-cached`, `tuned-wait`, `early-eviction`):

| Scenario | Pipeline (OTLP Port) | `decision_wait` | `num_traces` | `decision_cache` | Error Arrival | Expected Tempo Result |
|---|---|---:|---:|---|---:|---|
| `on-time` | `baseline` (`:4318`) | `5s` | `50000` | Off | `+1.0s` | **2 spans** (root + error) |
| `late-resident` | `baseline` (`:4318`) | `5s` | `50000` | Off | `+8.5s` | **0 spans** (decision stub kept in `idToTrace`) |
| `late-displaced` | `no_cache` (`:4319`) | `5s` | `10` | Off | `+8.5s` | **1 orphan ERROR span** (stub displaced) |
| `late-cached` | `with_cache` (`:4320`) | `5s` | `10` | `1000 / 1000` | `+8.5s` | **0 spans** (`non_sampled_cache` hit) |
| `tuned-wait` | `tuned_wait` (`:4321`) | `12s` | `50000` | `1000 / 1000` | `+8.5s` | **2 spans** (complete trace recovered!) |
| `early-eviction` | `early_eviction` (`:4322`) | `12s` | `2` | Off | `+0.5s` + burst | **0 spans** (evicted before decision) |

Open **Grafana (`http://127.0.0.1:3000`)** to inspect the live Alloy tail-sampling dashboard, or **Explore → Tempo** and paste any printed Target Trace ID from `trigger.py`.

## Unit Tests

```bash
python -B -m unittest -v test_trigger.py
```

## Teardown

```bash
docker compose down      # keep volumes
docker compose down -v   # remove containers and volumes
```
