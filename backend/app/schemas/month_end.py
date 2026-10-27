from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.tables.account_balance import AccountName


class MonthEndExpenseAdjustment(BaseModel):
    account: AccountName
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    description: str = Field(min_length=1, max_length=200)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("description cannot be blank")
        return cleaned


class MonthEndStockCount(BaseModel):
    item_name: str = Field(min_length=1, max_length=120)
    actual_quantity: Decimal = Field(ge=0, max_digits=14, decimal_places=3)

    @field_validator("item_name")
    @classmethod
    def normalize_item_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("item_name cannot be blank")
        return cleaned


class MonthEndCloseRequest(BaseModel):
    # Loan reclassification is system generated at every close, so it is not requested here.
    period: date
    accruals: list[MonthEndExpenseAdjustment] = Field(default_factory=list)
    prepaid_releases: list[MonthEndExpenseAdjustment] = Field(default_factory=list)
    stock_counts: list[MonthEndStockCount] = Field(default_factory=list)
    description: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_period_and_unique_adjustments(self):
        if self.period.day != 1:
            raise ValueError("period must be the first day of a month")
        stock_keys = [item.item_name.casefold() for item in self.stock_counts]
        if len(stock_keys) != len(set(stock_keys)):
            raise ValueError("stock_counts cannot contain duplicate items")
        return self
