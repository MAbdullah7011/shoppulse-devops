import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ["SKIP_DB_INIT"] = "true"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["WORK_ITERATIONS"] = "1000"

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["service"] == "order-service"
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


@patch("app.main.deduct_product_stock")
@patch("app.main.fetch_product_from_catalog")
def test_create_order_success(mock_fetch, mock_deduct, client):
    mock_fetch.return_value = {
        "id": 1,
        "sku": "SP-001",
        "name": "CloudEdge Keyboard",
        "price": 120.0,
        "stock": 10,
    }
    mock_deduct.return_value = {"id": 1, "stock": 8}

    resp = client.post(
        "/orders",
        json={"customer_name": "Ali Hassan", "product_id": 1, "quantity": 2},
    )
    assert resp.status_code == 201
    order = resp.json()
    assert order["customer_name"] == "Ali Hassan"
    assert order["product_name"] == "CloudEdge Keyboard"
    assert order["total_price"] == 240.0
    assert order["status"] == "CONFIRMED"
    assert len(order["verification_hash"]) == 32
    mock_deduct.assert_called_once_with(1, 2)

    stats = client.get("/orders/stats").json()
    assert stats["total_orders"] == 1
    assert stats["total_revenue"] == 240.0
    assert stats["total_items_sold"] == 2


@patch("app.main.fetch_product_from_catalog")
def test_create_order_insufficient_stock(mock_fetch, client):
    mock_fetch.return_value = {
        "id": 2,
        "sku": "SP-002",
        "name": "4K Monitor",
        "price": 399.0,
        "stock": 1,
    }
    resp = client.post(
        "/orders",
        json={"customer_name": "Sara Khan", "product_id": 2, "quantity": 5},
    )
    assert resp.status_code == 400
    assert "Insufficient stock" in resp.json()["detail"]


def test_analytics_compute_endpoint(client):
    resp = client.get("/orders/analytics/compute?iterations=2000")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "computed"
    assert body["iterations"] == 2000
    assert len(body["signature"]) == 32


def test_metrics_endpoint(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "http_requests_total" in resp.text
    assert "shoppulse_order_revenue_usd" in resp.text
