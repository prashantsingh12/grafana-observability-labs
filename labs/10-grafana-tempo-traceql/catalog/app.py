import os
import sqlite3
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlite3 import SQLite3Instrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "catalog-service")
APP_ENV = os.getenv("APP_ENV", "local")
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://tempo:4318").rstrip("/")
DB_PATH = os.getenv("DB_PATH", "/tmp/catalog.db")
VALID_MODES = {"fast", "slow", "nplus1"}

resource = Resource.create(
    {
        "service.name": SERVICE_NAME,
        "deployment.environment": APP_ENV,
    }
)
tracer_provider = TracerProvider(resource=resource)
tracer_provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{OTLP_ENDPOINT}/v1/traces"))
)
trace.set_tracer_provider(tracer_provider)

# Automatically creates db.system="sqlite" spans for every SQLite query.
SQLite3Instrumentor().instrument()


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                FOREIGN KEY (product_id) REFERENCES products(id)
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_product_id ON reviews(product_id);
            """
        )
        existing = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if existing == 0:
            categories = ["monitors", "keyboards", "audio", "cables", "docks"]
            products = [
                (i, f"Item {i:02d}", categories[i % len(categories)], round(19.99 + i * 7.5, 2))
                for i in range(1, 26)
            ]
            conn.executemany(
                "INSERT INTO products (id, name, category, price) VALUES (?, ?, ?, ?)",
                products,
            )
            reviews = []
            review_id = 1
            for prod_id in range(1, 26):
                for offset in range(4):
                    reviews.append((review_id, prod_id, 3 + ((prod_id + offset) % 3)))
                    review_id += 1
            conn.executemany(
                "INSERT INTO reviews (id, product_id, rating) VALUES (?, ?, ?)",
                reviews,
            )
            conn.commit()
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield
    tracer_provider.shutdown()


app = FastAPI(title="Lab 10 - Catalog Service", lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


def _current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return ""


def _slow_scan(_value: int) -> int:
    # Simulates an unindexed table scan inside a single SQL query (~400ms total for 10 rows).
    time.sleep(0.04)
    return 1


def _row_delay() -> int:
    # Adds subtle per-query latency so each N+1 query stands out in the waterfall.
    time.sleep(0.012)
    return 1


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/products")
def list_products(request: Request, mode: str = Query(default="fast")) -> dict:
    if mode not in VALID_MODES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid mode '{mode}'. Choose from: fast, slow, nplus1.",
        )

    conn = sqlite3.connect(DB_PATH)
    conn.create_function("slow_scan", 1, _slow_scan)
    conn.create_function("row_delay", 0, _row_delay)
    query_count = 0
    items: list[dict] = []

    try:
        if mode == "fast":
            rows = conn.execute(
                """
                SELECT p.id, p.name, p.price, COUNT(r.id), AVG(r.rating)
                FROM products p
                LEFT JOIN reviews r ON r.product_id = p.id
                GROUP BY p.id
                LIMIT 10
                """
            ).fetchall()
            query_count = 1
            items = [
                {"id": r[0], "name": r[1], "price": r[2], "review_count": r[3], "avg_rating": r[4]}
                for r in rows
            ]
        elif mode == "slow":
            rows = conn.execute(
                """
                SELECT p.id, p.name, p.price
                FROM products p
                WHERE slow_scan(p.id) = 1
                LIMIT 10
                """
            ).fetchall()
            query_count = 1
            items = [{"id": r[0], "name": r[1], "price": r[2]} for r in rows]
        else:
            # Classic N+1 query pattern: 1 query for products + 12 separate review queries.
            products = conn.execute("SELECT id, name, price FROM products LIMIT 12").fetchall()
            query_count = 1
            for prod_id, name, price in products:
                stats = conn.execute(
                    "SELECT COUNT(*), AVG(rating) FROM reviews WHERE product_id = ? AND row_delay() = 1",
                    (prod_id,),
                ).fetchone()
                query_count += 1
                items.append(
                    {
                        "id": prod_id,
                        "name": name,
                        "price": price,
                        "review_count": stats[0],
                        "avg_rating": stats[1],
                    }
                )
    finally:
        conn.close()

    return {
        "mode": mode,
        "query_count": query_count,
        "items_returned": len(items),
        "trace_id": _current_trace_id(),
        "received_traceparent": request.headers.get("traceparent", "") if request else "",
    }
