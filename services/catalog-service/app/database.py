import os
from datetime import datetime, timezone
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://shoppulse:shoppulse123@postgres-service:5432/shoppulse_db",
)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    category = Column(String(80), nullable=False, default="General")
    description = Column(String(500), nullable=False, default="")
    price = Column(Float, nullable=False)
    stock = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


DEFAULT_PRODUCTS = [
    {
        "sku": "SP-K8S-001",
        "name": "CloudEdge Mechanical Keyboard",
        "category": "Peripherals",
        "description": "Hot-swappable low-latency mechanical keyboard for DevOps engineers.",
        "price": 129.99,
        "stock": 50,
    },
    {
        "sku": "SP-K8S-002",
        "name": "MeshPro USB-C Hub 10-in-1",
        "category": "Accessories",
        "description": "Gigabit Ethernet, 4K HDMI, and 100W PD pass-through workstation hub.",
        "price": 64.50,
        "stock": 80,
    },
    {
        "sku": "SP-K8S-003",
        "name": "ClusterWatch 27-inch 4K Monitor",
        "category": "Displays",
        "description": "IPS color-accurate display ideal for Grafana dashboards and terminals.",
        "price": 389.00,
        "stock": 25,
    },
    {
        "sku": "SP-K8S-004",
        "name": "HyperNode NVMe 2TB SSD",
        "category": "Storage",
        "description": "PCIe Gen4 high-IOPS solid-state drive for container image caching.",
        "price": 159.00,
        "stock": 40,
    },
]


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Product).count() == 0:
            for item in DEFAULT_PRODUCTS:
                db.add(Product(**item))
            db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
