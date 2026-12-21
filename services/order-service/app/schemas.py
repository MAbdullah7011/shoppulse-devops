from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class OrderCreate(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=120)
    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=100)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_name: str
    product_id: int
    product_name: str
    quantity: int
    unit_price: float
    total_price: float
    verification_hash: str
    status: str
    created_at: Optional[datetime] = None
