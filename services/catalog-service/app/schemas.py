from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field(default="General", max_length=80)
    description: str = Field(default="", max_length=500)
    price: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)


class StockUpdate(BaseModel):
    delta: int = Field(..., description="Signed stock change (negative to deduct, positive to restock)")


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    category: str
    description: str
    price: float
    stock: int
    created_at: Optional[datetime] = None
