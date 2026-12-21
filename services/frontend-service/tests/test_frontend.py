from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "frontend-service"
    assert body["status"] == "healthy"


def test_homepage_renders_html():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "ShopPulse Cloud Storefront" in resp.text
    assert 'data-testid="order-form"' in resp.text
    assert 'data-testid="product-form"' in resp.text


@patch("app.main._proxy_get")
def test_system_status_aggregates_backends(mock_get):
    mock_get.side_effect = [
        {"service": "catalog-service", "status": "healthy", "database": "connected"},
        {"service": "order-service", "status": "healthy", "database": "connected"},
    ]
    resp = client.get("/api/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["frontend"]["status"] == "healthy"
    assert body["catalog"]["status"] == "healthy"
    assert body["orders"]["status"] == "healthy"


@patch("app.main._proxy_get")
def test_api_products_proxy(mock_get):
    mock_get.return_value = [
        {"id": 1, "sku": "SP-K8S-001", "name": "CloudEdge Keyboard", "price": 129.99, "stock": 50}
    ]
    resp = client.get("/api/products")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["sku"] == "SP-K8S-001"


@patch("app.main._proxy_post")
def test_api_orders_proxy(mock_post):
    mock_post.return_value = {
        "id": 10,
        "customer_name": "Bilal Tariq",
        "product_id": 1,
        "product_name": "CloudEdge Keyboard",
        "quantity": 2,
        "unit_price": 129.99,
        "total_price": 259.98,
        "verification_hash": "a" * 32,
        "status": "CONFIRMED",
    }
    resp = client.post(
        "/api/orders",
        json={"customer_name": "Bilal Tariq", "product_id": 1, "quantity": 2},
    )
    assert resp.status_code == 201
    assert resp.json()["id"] == 10


def test_metrics_endpoint():
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "http_requests_total" in resp.text
