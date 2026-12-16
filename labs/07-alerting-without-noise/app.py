"""FastAPI Orders API emitting both Prometheus /metrics and structured JSON logs with a fault toggle."""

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

SERVICE_NAME = "orders-api"
APP_ENV = os.getenv("APP_ENV", "local")
DEFAULT_LOG_FILE = "/var/log/orders-api/app.log"
FAULT_ACTIVE = False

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
    """Emit compact single-line JSON records for Alloy/Loki ingestion."""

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
app = FastAPI(title="Lab 07 Orders API (Metrics + Logs Alerting)")


def _record(route: str, status: int, elapsed_s: float) -> int:
    HTTP_REQUESTS_TOTAL.labels(route=route, status=str(status)).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(route=route).observe(elapsed_s)
    return round(elapsed_s * 1000)


@app.get("/health")
def health() -> dict[str, object]:
    start = time.perf_counter()
    latency_ms = _record("/health", 200, time.perf_counter() - start)
    log.info(
        "Health check passed",
        extra={"route": "/health", "status": 200, "latency_ms": latency_ms, "request_id": uuid.uuid4().hex[:8]},
    )
    return {"status": "ok", "fault_active": FAULT_ACTIVE}


@app.get("/orders")
def get_orders() -> JSONResponse:
    start = time.perf_counter()
    req_id = uuid.uuid4().hex[:8]
    if FAULT_ACTIVE:
        time.sleep(random.uniform(0.15, 0.35))
        latency_ms = _record("/orders", 500, time.perf_counter() - start)
        log.error(
            "Database connection pool exhausted while reading orders",
            extra={
                "route": "/orders",
                "status": 500,
                "latency_ms": latency_ms,
                "request_id": req_id,
                "error_code": "DB_POOL_EXHAUSTED",
            },
        )
        return JSONResponse(status_code=500, content={"request_id": req_id, "error_code": "DB_POOL_EXHAUSTED"})

    time.sleep(random.uniform(0.02, 0.07))
    latency_ms = _record("/orders", 200, time.perf_counter() - start)
    log.info(
        "Orders fetched successfully",
        extra={"route": "/orders", "status": 200, "latency_ms": latency_ms, "request_id": req_id},
    )
    return JSONResponse(status_code=200, content={"request_id": req_id, "orders": 4, "latency_ms": latency_ms})


@app.get("/error")
def force_error() -> JSONResponse:
    start = time.perf_counter()
    req_id = uuid.uuid4().hex[:8]
    latency_ms = _record("/error", 500, time.perf_counter() - start)
    log.error(
        "Synthetic internal error triggered",
        extra={
            "route": "/error",
            "status": 500,
            "latency_ms": latency_ms,
            "request_id": req_id,
            "error_code": "SYNTHETIC_ERROR",
        },
    )
    return JSONResponse(status_code=500, content={"request_id": req_id, "error_code": "SYNTHETIC_ERROR"})


def _set_fault(enabled: bool) -> dict[str, object]:
    global FAULT_ACTIVE
    FAULT_ACTIVE = enabled
    req_id = uuid.uuid4().hex[:8]
    if enabled:
        log.warning("Fault mode ENABLED on /orders", extra={"route": "/fault/on", "status": 200, "request_id": req_id})
    else:
        log.info("Fault mode DISABLED on /orders", extra={"route": "/fault/off", "status": 200, "request_id": req_id})
    return {"fault_active": FAULT_ACTIVE}


@app.post("/fault/on")
@app.get("/fault/on")
def fault_on() -> dict[str, object]:
    return _set_fault(True)


@app.post("/fault/off")
@app.get("/fault/off")
def fault_off() -> dict[str, object]:
    return _set_fault(False)


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
