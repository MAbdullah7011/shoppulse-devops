import hashlib
import os
import socket
import time
from contextlib import asynccontextmanager
from typing import List

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database import Order, get_db, init_db
from app.schemas import OrderCreate, OrderResponse

SERVICE_NAME = "order-service"
APP_VERSION = os.getenv("APP_VERSION", "v1.0.0")
CATALOG_SERVICE_URL = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8001")
WORK_ITERATIONS = int(os.getenv("WORK_ITERATIONS", "15000"))

# Prometheus Metrics
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the microservice",
    ["service", "method", "endpoint", "status_code"],
)
HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
ORDERS_CREATED_TOTAL = Counter(
    "shoppulse_orders_created_total",
    "Total number of confirmed orders created",
)
ORDER_REVENUE_GAUGE = Gauge(
    "shoppulse_order_revenue_usd",
    "Cumulative order revenue in USD",
)


def compute_invoice_hash(seed: str, iterations: int) -> str:
    """Deterministic PBKDF2-HMAC digest representing order signature/fraud scoring."""
    safe_iterations = max(1000, min(iterations, 500000))
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        seed.encode("utf-8"),
        b"shoppulse-order-salt",
        safe_iterations,
    )
    return digest.hex()[:32]


def fetch_product_from_catalog(product_id: int) -> dict:
    with httpx.Client(timeout=5.0) as client:
        resp = client.get(f"{CATALOG_SERVICE_URL}/products/{product_id}")
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Product not found in catalog")
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail="Catalog service returned an error")
    return resp.json()


def deduct_product_stock(product_id: int, quantity: int) -> dict:
    with httpx.Client(timeout=5.0) as client:
        resp = client.put(
            f"{CATALOG_SERVICE_URL}/products/{product_id}/stock",
            json={"delta": -quantity},
        )
    if resp.status_code == 400:
        detail = resp.json().get("detail", "Insufficient stock")
        raise HTTPException(status_code=400, detail=detail)
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail="Failed to update stock in catalog service")
    return resp.json()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("SKIP_DB_INIT", "false").lower() != "true":
        init_db()
    yield


app = FastAPI(
    title="ShopPulse Order Service",
    version=APP_VERSION,
    description="Handles order creation, catalog stock synchronization, analytics, and PostgreSQL persistence.",
    lifespan=lifespan,
)


@app.middleware("http")
async def prometheus_middleware(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start_time
    endpoint = request.url.path
    if endpoint != "/metrics":
        HTTP_REQUESTS_TOTAL.labels(
            service=SERVICE_NAME,
            method=request.method,
            endpoint=endpoint,
            status_code=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION.labels(
            service=SERVICE_NAME,
            method=request.method,
            endpoint=endpoint,
        ).observe(duration)
    return response


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unreachable: {exc}",
        )
    catalog_status = "unreachable"
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{CATALOG_SERVICE_URL}/health")
            if r.status_code == 200:
                catalog_status = "connected"
    except Exception:
        catalog_status = "unreachable"

    return {
        "service": SERVICE_NAME,
        "status": "healthy",
        "version": APP_VERSION,
        "hostname": socket.gethostname(),
        "database": db_status,
        "catalog_service": catalog_status,
    }


@app.get("/metrics")
def metrics(db: Session = Depends(get_db)):
    try:
        total_rev = db.query(func.coalesce(func.sum(Order.total_price), 0.0)).scalar()
        ORDER_REVENUE_GAUGE.set(float(total_rev or 0.0))
    except Exception:
        pass
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/orders", response_model=List[OrderResponse])
def list_orders(db: Session = Depends(get_db)):
    return db.query(Order).order_by(Order.id.desc()).all()


@app.get("/orders/stats")
def order_stats(db: Session = Depends(get_db)):
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    total_revenue = db.query(func.coalesce(func.sum(Order.total_price), 0.0)).scalar() or 0.0
    total_items = db.query(func.coalesce(func.sum(Order.quantity), 0)).scalar() or 0
    return {
        "total_orders": int(total_orders),
        "total_revenue": round(float(total_revenue), 2),
        "total_items_sold": int(total_items),
        "served_by_pod": socket.gethostname(),
        "version": APP_VERSION,
    }


@app.get("/orders/analytics/compute")
def compute_analytics(
    iterations: int = Query(default=45000, ge=1000, le=300000),
    db: Session = Depends(get_db),
):
    """CPU-intensive pricing/risk analytics endpoint used to validate HPA autoscaling."""
    start = time.perf_counter()
    order_count = db.query(func.count(Order.id)).scalar() or 0
    digest = compute_invoice_hash(f"analytics-{order_count}-{time.time_ns()}", iterations)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "status": "computed",
        "orders_analyzed": int(order_count),
        "iterations": iterations,
        "signature": digest,
        "compute_ms": elapsed_ms,
        "served_by_pod": socket.gethostname(),
    }


@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@app.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    try:
        product = fetch_product_from_catalog(payload.product_id)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"Catalog service unavailable: {exc}")

    if product["stock"] < payload.quantity:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient stock for '{product['name']}'. Available: {product['stock']}",
        )

    unit_price = float(product["price"])
    total_price = round(unit_price * payload.quantity, 2)
    verification_hash = compute_invoice_hash(
        f"{payload.customer_name}:{payload.product_id}:{payload.quantity}:{total_price}",
        WORK_ITERATIONS,
    )

    try:
        deduct_product_stock(payload.product_id, payload.quantity)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"Catalog service unavailable during stock update: {exc}")

    order = Order(
        customer_name=payload.customer_name.strip(),
        product_id=payload.product_id,
        product_name=product["name"],
        quantity=payload.quantity,
        unit_price=unit_price,
        total_price=total_price,
        verification_hash=verification_hash,
        status="CONFIRMED",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    ORDERS_CREATED_TOTAL.inc()
    return order
