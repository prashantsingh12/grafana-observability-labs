"""FastAPI Orders & Payments service emitting compact JSON logs for LogQL debugging."""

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
PAYMENT_PROVIDERS = ("stripe", "adyen", "razorpay")


class JsonFormatter(logging.Formatter):
    """Render each log record as a single compact JSON line for Alloy and Loki."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "env": APP_ENV,
            "message": record.getMessage(),
        }
        extra_keys = (
            "route",
            "method",
            "status",
            "latency_ms",
            "request_id",
            "user_id",
            "provider",
            "amount_usd",
            "error_code",
        )
        for key in extra_keys:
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
app = FastAPI(title="Lab 06 Orders & Payments API (LogQL Debugging)")


def _request_context() -> tuple[str, str]:
    request_id = f"req_{uuid.uuid4().hex[:8]}"
    user_id = f"usr_{random.randint(1001, 1080)}"
    return request_id, user_id


@app.get("/health")
def health() -> dict[str, str]:
    request_id, user_id = _request_context()
    log.info(
        "Health check passed",
        extra={
            "route": "/health",
            "method": "GET",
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
    time.sleep(random.uniform(0.015, 0.075))
    latency_ms = round((time.perf_counter() - start) * 1000)

    log.info(
        "Fetched order history",
        extra={
            "route": "/orders",
            "method": "GET",
            "status": 200,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "user_id": user_id,
        },
    )
    return {"request_id": request_id, "orders": 4, "latency_ms": latency_ms}


def _process_payment(force_error: bool = False) -> JSONResponse:
    start = time.perf_counter()
    request_id, user_id = _request_context()
    provider = random.choice(PAYMENT_PROVIDERS)
    amount_usd = round(random.uniform(12.0, 240.0), 2)
    roll = 0.95 if force_error else random.random()

    if roll < 0.65:
        time.sleep(random.uniform(0.025, 0.110))
        latency_ms = round((time.perf_counter() - start) * 1000)
        log.info(
            "Payment authorized",
            extra={
                "route": "/payments",
                "method": "POST",
                "status": 200,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "user_id": user_id,
                "provider": provider,
                "amount_usd": amount_usd,
            },
        )
        return JSONResponse(
            status_code=200,
            content={"request_id": request_id, "paid": True, "provider": provider},
        )

    if roll < 0.80:
        time.sleep(random.uniform(0.280, 0.620))
        latency_ms = round((time.perf_counter() - start) * 1000)
        log.warning(
            "Slow response from upstream payment gateway",
            extra={
                "route": "/payments",
                "method": "POST",
                "status": 200,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "user_id": user_id,
                "provider": provider,
                "amount_usd": amount_usd,
            },
        )
        return JSONResponse(
            status_code=200,
            content={"request_id": request_id, "paid": True, "slow": True},
        )

    if roll < 0.88:
        time.sleep(random.uniform(0.040, 0.100))
        latency_ms = round((time.perf_counter() - start) * 1000)
        log.warning(
            "Payment declined by issuing bank",
            extra={
                "route": "/payments",
                "method": "POST",
                "status": 402,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "user_id": user_id,
                "provider": provider,
                "amount_usd": amount_usd,
                "error_code": "CARD_DECLINED",
            },
        )
        return JSONResponse(
            status_code=402,
            content={"request_id": request_id, "error_code": "CARD_DECLINED"},
        )

    time.sleep(random.uniform(0.260, 0.520))
    latency_ms = round((time.perf_counter() - start) * 1000)
    error_code = "RATE_LIMIT_EXCEEDED" if roll < 0.93 else "PAYMENT_GATEWAY_TIMEOUT"
    status_code = 429 if error_code == "RATE_LIMIT_EXCEEDED" else 502
    log.error(
        "Payment capture failed",
        extra={
            "route": "/payments",
            "method": "POST",
            "status": status_code,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "user_id": user_id,
            "provider": provider,
            "amount_usd": amount_usd,
            "error_code": error_code,
        },
    )
    return JSONResponse(
        status_code=status_code,
        content={"request_id": request_id, "error_code": error_code, "provider": provider},
    )


@app.post("/payments")
def create_payment(fail: bool = False) -> JSONResponse:
    return _process_payment(force_error=fail)


@app.get("/payments")
def create_payment_get(fail: bool = False) -> JSONResponse:
    return _process_payment(force_error=fail)


@app.post("/refunds")
@app.get("/refunds")
def process_refund() -> JSONResponse:
    start = time.perf_counter()
    request_id, user_id = _request_context()
    provider = random.choice(PAYMENT_PROVIDERS)
    amount_usd = round(random.uniform(10.0, 120.0), 2)

    if random.random() < 0.80:
        time.sleep(random.uniform(0.030, 0.090))
        latency_ms = round((time.perf_counter() - start) * 1000)
        log.info(
            "Refund issued",
            extra={
                "route": "/refunds",
                "method": "POST",
                "status": 200,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "user_id": user_id,
                "provider": provider,
                "amount_usd": amount_usd,
            },
        )
        return JSONResponse(status_code=200, content={"request_id": request_id, "refunded": True})

    time.sleep(random.uniform(0.140, 0.250))
    latency_ms = round((time.perf_counter() - start) * 1000)
    log.error(
        "Ledger lock conflict while recording refund",
        extra={
            "route": "/refunds",
            "method": "POST",
            "status": 500,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "user_id": user_id,
            "provider": provider,
            "amount_usd": amount_usd,
            "error_code": "LEDGER_LOCK_CONFLICT",
        },
    )
    return JSONResponse(
        status_code=500,
        content={"request_id": request_id, "error_code": "LEDGER_LOCK_CONFLICT"},
    )
