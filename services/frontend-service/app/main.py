import os
import socket
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

SERVICE_NAME = "frontend-service"
APP_VERSION = os.getenv("APP_VERSION", "v1.0.0")
CATALOG_SERVICE_URL = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8001")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:8002")

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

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

app = FastAPI(
    title="ShopPulse Frontend & API Gateway",
    version=APP_VERSION,
    description="Web UI and Backend-for-Frontend orchestrating Catalog and Order microservices.",
)


class ProductInput(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field(default="General", max_length=80)
    description: str = Field(default="", max_length=500)
    price: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)


class OrderInput(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=120)
    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=100)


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


def _proxy_get(url: str, params: Optional[dict] = None, timeout: float = 5.0):
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(url, params=params)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"Upstream service unreachable: {exc}")
    if resp.status_code >= 400:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return resp.json()


def _proxy_post(url: str, payload: dict, timeout: float = 10.0):
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"Upstream service unreachable: {exc}")
    if resp.status_code >= 400:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return resp.json()


@app.get("/health")
def health():
    return {
        "service": SERVICE_NAME,
        "status": "healthy",
        "version": APP_VERSION,
        "hostname": socket.gethostname(),
    }


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/status")
def system_status():
    catalog_health = {"status": "down"}
    order_health = {"status": "down"}
    try:
        catalog_health = _proxy_get(f"{CATALOG_SERVICE_URL}/health", timeout=2.5)
    except HTTPException:
        pass
    try:
        order_health = _proxy_get(f"{ORDER_SERVICE_URL}/health", timeout=2.5)
    except HTTPException:
        pass

    return {
        "frontend": {
            "service": SERVICE_NAME,
            "status": "healthy",
            "version": APP_VERSION,
            "hostname": socket.gethostname(),
        },
        "catalog": catalog_health,
        "orders": order_health,
    }


@app.get("/api/products")
def api_list_products(q: Optional[str] = Query(default=None)):
    params = {"q": q} if q else None
    return _proxy_get(f"{CATALOG_SERVICE_URL}/products", params=params)


@app.post("/api/products", status_code=201)
def api_create_product(payload: ProductInput):
    return _proxy_post(f"{CATALOG_SERVICE_URL}/products", payload.model_dump())


@app.get("/api/orders")
def api_list_orders():
    return _proxy_get(f"{ORDER_SERVICE_URL}/orders")


@app.post("/api/orders", status_code=201)
def api_create_order(payload: OrderInput):
    return _proxy_post(f"{ORDER_SERVICE_URL}/orders", payload.model_dump())


@app.get("/api/stats")
def api_stats():
    return _proxy_get(f"{ORDER_SERVICE_URL}/orders/stats")


@app.get("/api/compute")
def api_compute(iterations: int = Query(default=45000, ge=1000, le=300000)):
    """Proxies CPU-bound analytics compute request to order-service for HPA load testing."""
    return _proxy_get(
        f"{ORDER_SERVICE_URL}/orders/analytics/compute",
        params={"iterations": iterations},
        timeout=15.0,
    )


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_version": APP_VERSION,
            "hostname": socket.gethostname(),
        },
    )
