"""
Locust Load Testing Suite for ShopPulse Microservices.

Usage:
    locust -f load-testing/locustfile.py --host http://<MINIKUBE_IP>:30080

Headless example (50 users, 5/sec spawn rate, 2 minutes):
    locust -f load-testing/locustfile.py --host http://<MINIKUBE_IP>:30080 \
        --headless -u 50 -r 5 -t 2m --csv=load-testing/results/locust_high_load
"""
from locust import HttpUser, between, task


class ShopPulseUser(HttpUser):
    wait_time = between(0.2, 0.8)

    @task(3)
    def browse_catalog(self):
        self.client.get("/api/products", name="GET /api/products")

    @task(2)
    def check_order_stats(self):
        self.client.get("/api/stats", name="GET /api/stats")

    @task(1)
    def view_orders(self):
        self.client.get("/api/orders", name="GET /api/orders")

    @task(6)
    def compute_order_analytics(self):
        """CPU-intensive pricing/risk analytics call routed to order-service to exercise HPA."""
        self.client.get(
            "/api/compute?iterations=55000",
            name="GET /api/compute (HPA CPU Load)",
            timeout=15,
        )
