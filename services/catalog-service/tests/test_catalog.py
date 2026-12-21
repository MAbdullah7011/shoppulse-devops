import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ["SKIP_DB_INIT"] = "true"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app.database import Base, Product, get_db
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
    body = resp.json()
    assert body["service"] == "catalog-service"
    assert body["status"] == "healthy"
    assert body["database"] == "connected"


def test_create_and_list_products(client):
    payload = {
        "sku": "TEST-001",
        "name": "DevOps Docker Mug",
        "category": "Swag",
        "description": "Ceramic mug for late-night deployments",
        "price": 19.99,
        "stock": 25,
    }
    create_resp = client.post("/products", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["sku"] == "TEST-001"
    assert created["stock"] == 25

    list_resp = client.get("/products")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["name"] == "DevOps Docker Mug"


def test_duplicate_sku_returns_409(client):
    payload = {
        "sku": "DUP-001",
        "name": "Server Rack",
        "category": "Hardware",
        "price": 499.0,
        "stock": 5,
    }
    assert client.post("/products", json=payload).status_code == 201
    dup = client.post("/products", json=payload)
    assert dup.status_code == 409


def test_search_products(client):
    client.post(
        "/products",
        json={"sku": "S1", "name": "Kubernetes Guide", "category": "Books", "price": 35.0, "stock": 10},
    )
    client.post(
        "/products",
        json={"sku": "S2", "name": "Mechanical Keyboard", "category": "Peripherals", "price": 99.0, "stock": 15},
    )
    resp = client.get("/products?q=Kubernetes")
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["sku"] == "S1"


def test_update_stock_success_and_insufficient(client):
    created = client.post(
        "/products",
        json={"sku": "STK-1", "name": "NVMe Drive", "category": "Storage", "price": 120.0, "stock": 10},
    ).json()
    pid = created["id"]

    deduct = client.put(f"/products/{pid}/stock", json={"delta": -4})
    assert deduct.status_code == 200
    assert deduct.json()["stock"] == 6

    over_deduct = client.put(f"/products/{pid}/stock", json={"delta": -10})
    assert over_deduct.status_code == 400


def test_delete_product_and_metrics(client):
    created = client.post(
        "/products",
        json={"sku": "DEL-1", "name": "Temp Item", "category": "Misc", "price": 9.99, "stock": 3},
    ).json()
    pid = created["id"]

    del_resp = client.delete(f"/products/{pid}")
    assert del_resp.status_code == 204
    assert client.get(f"/products/{pid}").status_code == 404

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "http_requests_total" in metrics_resp.text
    assert "shoppulse_catalog_products_total" in metrics_resp.text
