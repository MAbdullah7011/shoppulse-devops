import os
import socket
import time
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Product, get_db, init_db
from app.schemas import ProductCreate, ProductResponse, StockUpdate

SERVICE_NAME = "catalog-service"
APP_VERSION = os.getenv("APP_VERSION", "v1.0.0")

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
CATALOG_PRODUCTS_GAUGE = Gauge(
    "shoppulse_catalog_products_total",
    "Current total number of products in catalog",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("SKIP_DB_INIT", "false").lower() != "true":
        init_db()
    yield


app = FastAPI(
    title="ShopPulse Catalog Service",
    version=APP_VERSION,
    description="Manages product inventory and pricing with PostgreSQL persistence.",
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
    return {
        "service": SERVICE_NAME,
        "status": "healthy",
        "version": APP_VERSION,
        "hostname": socket.gethostname(),
        "database": db_status,
    }


@app.get("/metrics")
def metrics(db: Session = Depends(get_db)):
    try:
        CATALOG_PRODUCTS_GAUGE.set(db.query(Product).count())
    except Exception:
        pass
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/products", response_model=List[ProductResponse])
def list_products(
    q: Optional[str] = Query(default=None, description="Search query by name, SKU, or category"),
    db: Session = Depends(get_db),
):
    query = db.query(Product)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            (Product.name.ilike(pattern))
            | (Product.sku.ilike(pattern))
            | (Product.category.ilike(pattern))
        )
    return query.order_by(Product.id.asc()).all()


@app.get("/products/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@app.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    product = Product(**payload.model_dump())
    db.add(product)
    try:
        db.commit()
        db.refresh(product)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Product with SKU '{payload.sku}' already exists")
    CATALOG_PRODUCTS_GAUGE.set(db.query(Product).count())
    return product


@app.put("/products/{product_id}/stock", response_model=ProductResponse)
def update_stock(product_id: int, payload: StockUpdate, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    new_stock = product.stock + payload.delta
    if new_stock < 0:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient stock. Available: {product.stock}, requested change: {payload.delta}",
        )
    product.stock = new_stock
    db.commit()
    db.refresh(product)
    return product


@app.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(product)
    db.commit()
    CATALOG_PRODUCTS_GAUGE.set(db.query(Product).count())
    return Response(status_code=status.HTTP_204_NO_CONTENT)
