from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InventoryItemCreate(BaseModel):
    """Opening stock: splits existing (opening) inventory value into a named product."""

    item_name: str = Field(min_length=1, max_length=120)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(gt=0, max_digits=14, decimal_places=4)

    @field_validator("item_name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("item_name cannot be blank")
        return value


class InventoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_name: str
    quantity: Decimal
    total_cost: Decimal
    average_unit_cost: Decimal


class InventoryReconciliationCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=120)
    actual_quantity: Decimal = Field(ge=0, max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("item_name", "reason")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("value cannot be blank")
        return cleaned