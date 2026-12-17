"""FastAPI Checkout API emitting unified Prometheus /metrics and correlated JSON logs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import random
import time
import uuid

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

SERVICE_NAME = "checkout-api"
APP_ENV = os.getenv("APP_ENV", "local")
DEFAULT_LOG_FILE = "/var/log/checkout-api/app.log"
SPIKE_ACTIVE = False

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests grouped by route and status code.",
    labelnames=("route", "status"),
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency distribution in seconds.",
    labelnames=("route",),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)


class JsonFormatter(logging.Formatter):
    """Emit compact single-line JSON logs with shared service/env/request_id fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "env": APP_ENV,
            "message": record.getMessage(),
        }
        for key in ("route", "status", "latency_ms", "request_id", "error_code"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        return json.dumps(payload, separators=(",", ":"))


def _build_logger() -> logging.Logger:
    logger = logging.getLogger(SERVICE_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger

    formatter = JsonFormatter()
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    requested_path = Path(os.getenv("LOG_FILE", DEFAULT_LOG_FILE))
    try:
        requested_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            requested_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
    except OSError:
        fallback_path = Path(__file__).resolve().parent / "app.log"
        file_handler = RotatingFileHandler(
            fallback_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )

    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


log = _build_logger()
app = FastAPI(title="Lab 08 Checkout API (Metrics-to-Logs Correlation)")


def _record_metrics(route: str, status: int, elapsed_s: float) -> int:
    HTTP_REQUESTS_TOTAL.labels(route=route, status=str(status)).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(route=route).observe(elapsed_s)
    return round(elapsed_s * 1000)


@app.get("/health")
def health() -> dict[str, object]:
    start = time.perf_counter()
    latency_ms = _record_metrics("/health", 200, time.perf_counter() - start)
    log.info(
        "Health check passed",
        extra={"route": "/health", "status": 200, "latency_ms": latency_ms, "request_id": uuid.uuid4().hex[:8]},
    )
    return {"status": "ok", "spike_active": SPIKE_ACTIVE}


@app.get("/catalog")
def catalog() -> dict[str, object]:
    start = time.perf_counter()
    req_id = uuid.uuid4().hex[:8]
    time.sleep(random.uniform(0.015, 0.050))
    latency_ms = _record_metrics("/catalog", 200, time.perf_counter() - start)
    log.info(
        "Catalog loaded",
        extra={"route": "/catalog", "status": 200, "latency_ms": latency_ms, "request_id": req_id},
    )
    return {"request_id": req_id, "items": 12, "latency_ms": latency_ms}


def _handle_checkout() -> JSONResponse:
    start = time.perf_counter()
    req_id = uuid.uuid4().hex[:8]
    log.info(
        "Starting checkout",
        extra={"route": "/checkout", "request_id": req_id},
    )

    if SPIKE_ACTIVE:
        if random.random() < 0.70:
            time.sleep(random.uniform(0.45, 0.90))
            latency_ms = _record_metrics("/checkout", 500, time.perf_counter() - start)
            err_code = random.choice(["DB_DEADLOCK", "PAYMENT_TIMEOUT"])
            log.error(
                "Checkout failed during downstream call",
                extra={
                    "route": "/checkout",
                    "status": 500,
                    "latency_ms": latency_ms,
                    "request_id": req_id,
                    "error_code": err_code,
                },
            )
            return JSONResponse(status_code=500, content={"request_id": req_id, "error_code": err_code})

        time.sleep(random.uniform(0.35, 0.65))
        latency_ms = _record_metrics("/checkout", 200, time.perf_counter() - start)
        log.warning(
            "Checkout slow under lock contention",
            extra={"route": "/checkout", "status": 200, "latency_ms": latency_ms, "request_id": req_id},
        )
        return JSONResponse(status_code=200, content={"request_id": req_id, "slow": True, "latency_ms": latency_ms})

    time.sleep(random.uniform(0.04, 0.12))
    latency_ms = _record_metrics("/checkout", 200, time.perf_counter() - start)
    log.info(
        "Checkout completed",
        extra={"route": "/checkout", "status": 200, "latency_ms": latency_ms, "request_id": req_id},
    )
    return JSONResponse(status_code=200, content={"request_id": req_id, "ok": True, "latency_ms": latency_ms})


@app.post("/checkout")
def checkout_post() -> JSONResponse:
    return _handle_checkout()


@app.get("/checkout")
def checkout_get() -> JSONResponse:
    return _handle_checkout()


def _set_spike(enabled: bool) -> dict[str, object]:
    global SPIKE_ACTIVE
    SPIKE_ACTIVE = enabled
    req_id = uuid.uuid4().hex[:8]
    if enabled:
        log.warning("Checkout spike mode ENABLED", extra={"route": "/spike/on", "status": 200, "request_id": req_id})
    else:
        log.info("Checkout spike mode DISABLED", extra={"route": "/spike/off", "status": 200, "request_id": req_id})
    return {"spike_active": SPIKE_ACTIVE}


@app.post("/spike/on")
@app.get("/spike/on")
def spike_on() -> dict[str, object]:
    return _set_spike(True)


@app.post("/spike/off")
@app.get("/spike/off")
def spike_off() -> dict[str, object]:
    return _set_spike(False)


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
