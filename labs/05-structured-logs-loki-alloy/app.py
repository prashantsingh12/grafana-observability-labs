"""FastAPI Orders & Payments service emitting single-line structured JSON logs."""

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

from fastapi import FastAPI
from fastapi.responses import JSONResponse

SERVICE_NAME = "orders-api"
APP_ENV = os.getenv("APP_ENV", "local")
DEFAULT_LOG_FILE = "/var/log/orders-api/app.log"


class JsonFormatter(logging.Formatter):
    """Render every log record as a single compact JSON line for Loki/Alloy ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "env": APP_ENV,
            "message": record.getMessage(),
        }
        for key in ("route", "status", "latency_ms", "request_id", "user_id", "error_code"):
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
app = FastAPI(title="Lab 05 Orders API (Structured JSON Logs)")


def _request_context() -> tuple[str, str]:
    request_id = uuid.uuid4().hex[:8]
    user_id = f"usr_{random.randint(1001, 1050)}"
    return request_id, user_id


@app.get("/health")
def health() -> dict[str, str]:
    request_id, user_id = _request_context()
    log.info(
        "Health check passed",
        extra={
            "route": "/health",
            "status": 200,
            "latency_ms": 2,
            "request_id": request_id,
            "user_id": user_id,
        },
    )
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/orders")
def list_orders() -> dict[str, object]:
    start = time.perf_counter()
    request_id, user_id = _request_context()
    time.sleep(random.uniform(0.015, 0.080))
    latency_ms = round((time.perf_counter() - start) * 1000)

    log.info(
        "Fetched recent orders",
        extra={
            "route": "/orders",
            "status": 200,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "user_id": user_id,
        },
    )
    return {"request_id": request_id, "orders": 3, "latency_ms": latency_ms}


def _handle_payment() -> JSONResponse:
    start = time.perf_counter()
    request_id, user_id = _request_context()
    roll = random.random()

    if roll < 0.70:
        time.sleep(random.uniform(0.030, 0.120))
        latency_ms = round((time.perf_counter() - start) * 1000)
        log.info(
            "Payment authorized",
            extra={
                "route": "/payments",
                "status": 200,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "user_id": user_id,
            },
        )
        return JSONResponse(status_code=200, content={"request_id": request_id, "paid": True})

    if roll < 0.85:
        time.sleep(random.uniform(0.300, 0.700))
        latency_ms = round((time.perf_counter() - start) * 1000)
        log.warning(
            "Upstream payment gateway responded slowly",
            extra={
                "route": "/payments",
                "status": 200,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "user_id": user_id,
            },
        )
        return JSONResponse(
            status_code=200,
            content={"request_id": request_id, "paid": True, "slow": True},
        )

    time.sleep(random.uniform(0.250, 0.500))
    latency_ms = round((time.perf_counter() - start) * 1000)
    log.error(
        "Payment gateway timed out during capture",
        extra={
            "route": "/payments",
            "status": 502,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "user_id": user_id,
            "error_code": "PAYMENT_GATEWAY_TIMEOUT",
        },
    )
    return JSONResponse(
        status_code=502,
        content={"request_id": request_id, "error_code": "PAYMENT_GATEWAY_TIMEOUT"},
    )


@app.post("/payments")
def create_payment() -> JSONResponse:
    return _handle_payment()


@app.get("/payments")
def create_payment_get() -> JSONResponse:
    return _handle_payment()


@app.get("/error")
def trigger_error() -> JSONResponse:
    request_id, user_id = _request_context()
    log.error(
        "Inventory row lock timeout while reserving stock",
        extra={
            "route": "/error",
            "status": 500,
            "latency_ms": 185,
            "request_id": request_id,
            "user_id": user_id,
            "error_code": "INVENTORY_LOCK_TIMEOUT",
        },
    )
    return JSONResponse(
        status_code=500,
        content={"request_id": request_id, "error_code": "INVENTORY_LOCK_TIMEOUT"},
    )
