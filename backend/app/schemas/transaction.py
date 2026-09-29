from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.transaction import (
    PARTIAL_PAYMENT_TYPES,
    STOCK_TYPES,
    PaymentMethod,
    TransactionType,
)


class TransactionCreate(BaseModel):
    transaction_date: date
    transaction_type: TransactionType
    # Required for everything except inventory_sold, where it is calculated
    # automatically (quantity x average unit cost) and must be left out.
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    # Only for sales, operating expenses, inventory purchases, fixed asset purchases.
    # Omitted = fully paid. 0 = fully on credit.
    amount_paid: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    payment_method: Optional[PaymentMethod] = None
    to_account: Optional[PaymentMethod] = None  # transfers only
    # Only for inventory_purchase and inventory_sold
    item_name: Optional[str] = Field(default=None, max_length=120)
    quantity: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=3)
    party_name: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_consistency(self):
        t = self.transaction_type
        has_party = bool((self.party_name or "").strip())

        if self.transaction_date > date.today():
            raise ValueError("transaction_date cannot be in the future")

        if t == TransactionType.INVENTORY_SOLD:
            if self.amount is not None:
                raise ValueError(
                    "amount is calculated automatically for inventory_sold "
                    "(quantity x average unit cost); leave it out"
                )
        elif self.amount is None:
            raise ValueError("amount is required for this transaction type")

        if t in STOCK_TYPES:
            if not (self.item_name or "").strip():
                raise ValueError("item_name is required for inventory purchases and inventory sold")
            if self.quantity is None:
                raise ValueError("quantity is required for inventory purchases and inventory sold")
            if self.quantity <= 0:
                raise ValueError("quantity must be greater than zero")
        elif t == TransactionType.INVENTORY_ADJUSTMENT:
            if not (self.item_name or "").strip():
                raise ValueError("item_name is required for inventory adjustments")
            if self.quantity is None or self.quantity == 0:
                raise ValueError("quantity must be nonzero for inventory adjustments")
        elif self.item_name is not None or self.quantity is not None:
            raise ValueError("item_name and quantity only apply to inventory_purchase and inventory_sold")

        if t not in (TransactionType.INVENTORY_SOLD, TransactionType.INVENTORY_ADJUSTMENT) and self.payment_method is None:
            raise ValueError("payment_method is required for this transaction type")

        if t == TransactionType.TRANSFER:
            if self.to_account is None:
                raise ValueError("to_account is required for transfers")
            if self.to_account == self.payment_method:
                raise ValueError("Transfer source and destination must be different accounts")
        elif self.to_account is not None:
            raise ValueError("to_account is only used for transfers")

        if t in PARTIAL_PAYMENT_TYPES:
            if self.amount_paid is not None and self.amount_paid > self.amount:
                raise ValueError("amount_paid cannot exceed amount")
            paid = self.amount if self.amount_paid is None else self.amount_paid
            if paid < self.amount and not has_party:
                raise ValueError("party_name is required when part of the amount is on credit")
        elif self.amount_paid is not None:
            raise ValueError(
                "amount_paid only applies to sales, operating expenses, "
                "inventory purchases and fixed asset purchases"
            )

        if t in (TransactionType.CUSTOMER_PAYMENT, TransactionType.SUPPLIER_PAYMENT) and not has_party:
            raise ValueError("party_name (customer or supplier) is required for this transaction type")

        return self


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: UUID
    transaction_date: date
    transaction_type: TransactionType
    amount: Decimal
    amount_paid: Optional[Decimal] = None
    payment_method: Optional[PaymentMethod] = None
    to_account: Optional[PaymentMethod] = None
    item_name: Optional[str] = None
    quantity: Optional[Decimal] = None
    party_name: Optional[str] = None
    description: Optional[str] = None
    created_at: Optional[datetime] = None