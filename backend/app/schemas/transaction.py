from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.tables.transaction import PARTIAL_PAYMENT_TYPES, STOCK_TYPES, PaymentMethod, TransactionType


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
    # Inventory details; required for tracked inventory purchases/sales.
    item_name: Optional[str] = Field(default=None, max_length=120)
    quantity: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=3)
    party_name: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    # Finance-team fields
    cost: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    asset_name: Optional[str] = Field(default=None, max_length=120)
    useful_life_years: Optional[int] = Field(default=None, ge=1, le=100)
    lender: Optional[str] = Field(default=None, max_length=120)
    lender_type: Optional[str] = None
    term_months: Optional[int] = Field(default=None, ge=1, le=600)
    interest_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    loan_id: Optional[int] = Field(default=None, gt=0)
    loan_account: Optional[str] = Field(default=None, exclude=True)
    current_portion_amount: Optional[Decimal] = Field(default=None, exclude=True)
    current_portion_account: Optional[str] = Field(default=None, exclude=True)
    linked_transaction_id: Optional[int] = Field(default=None, gt=0, exclude=True)
    return_of_transaction_id: Optional[int] = Field(default=None, gt=0)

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
        elif t == TransactionType.PRODUCT_SALE:
            has_item = bool((self.item_name or "").strip())
            if has_item != (self.quantity is not None):
                raise ValueError("item_name and quantity must be provided together for a product sale")
            if self.quantity is not None and self.quantity <= 0:
                raise ValueError("quantity must be greater than zero")
        elif t == TransactionType.SALES_RETURN:
            has_return_stock = bool((self.item_name or "").strip())
            if has_return_stock != (self.quantity is not None) or has_return_stock != (self.cost is not None):
                raise ValueError("item_name, quantity and cost must be provided together when returned stock is restocked")
            if self.quantity is not None and self.quantity <= 0:
                raise ValueError("returned quantity must be greater than zero")
            if self.return_of_transaction_id is None:
                raise ValueError("return_of_transaction_id is required for a sales return")
        elif t == TransactionType.SUPPLIER_RETURN:
            if not (self.item_name or "").strip() or self.quantity is None:
                raise ValueError("item_name and quantity are required for a supplier return")
            if self.quantity <= 0:
                raise ValueError("returned quantity must be greater than zero")
            if self.return_of_transaction_id is None:
                raise ValueError("return_of_transaction_id is required for a supplier return")
        elif self.item_name is not None or self.quantity is not None:
            raise ValueError("item_name and quantity only apply to inventory_purchase and inventory_sold")

        if t not in (
            TransactionType.INVENTORY_SOLD,
            TransactionType.INVENTORY_ADJUSTMENT,
            TransactionType.DEPOSIT_APPLICATION,
            TransactionType.SALES_RETURN,
            TransactionType.SUPPLIER_RETURN,
        ) and self.payment_method is None:
            raise ValueError("payment_method is required for this transaction type")

        if t == TransactionType.TRANSFER:
            if self.to_account is None:
                raise ValueError("to_account is required for transfers")
            if self.to_account == self.payment_method:
                raise ValueError("Transfer source and destination must be different accounts")
        elif self.to_account is not None:
            raise ValueError("to_account is only used for transfers")

        if t not in {TransactionType.PRODUCT_SALE, TransactionType.SALES_RETURN} and self.cost is not None:
            raise ValueError("cost only applies to product sales")
        if (
            t not in {TransactionType.SALES_RETURN, TransactionType.SUPPLIER_RETURN}
            and self.return_of_transaction_id is not None
        ):
            raise ValueError("return_of_transaction_id only applies to sales and supplier returns")

        if t == TransactionType.EQUIPMENT_PURCHASE:
            if not (self.asset_name or "").strip():
                raise ValueError("asset_name is required for equipment purchases")
            if self.useful_life_years is None:
                raise ValueError("useful_life_years is required for equipment purchases")
        elif self.asset_name is not None or self.useful_life_years is not None:
            raise ValueError("asset_name and useful_life_years only apply to equipment purchases")

        if t == TransactionType.LOAN_RECEIVED:
            # Every loan creates a loan record classified by lender type and term.
            if not (self.lender or "").strip():
                raise ValueError("lender is required for a loan received")
            if self.lender_type not in {"bank_mfi", "family_informal"}:
                raise ValueError("lender_type must be bank_mfi or family_informal")
            if self.term_months is None:
                raise ValueError("term_months is required for a loan received")
        elif self.lender is not None or self.lender_type is not None or self.term_months is not None:
            raise ValueError("lender details only apply to loan_received")

        if t == TransactionType.LOAN_REPAYMENT:
            if self.loan_id is None:
                raise ValueError("loan_id is required for a loan repayment; choose the loan being repaid")
            if self.interest_amount is not None and self.interest_amount > self.amount:
                raise ValueError("interest_amount cannot exceed the repayment amount")
        elif self.interest_amount is not None:
            raise ValueError("interest_amount only applies to loan_repayment")
        if t != TransactionType.LOAN_REPAYMENT and self.loan_id is not None:
            raise ValueError("loan_id only applies to loan_repayment")

        if t in {TransactionType.OTHER_INCOME, TransactionType.OTHER_COST}:
            if not (self.description or "").strip():
                raise ValueError("description is required for this transaction type")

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

        if t in (
            TransactionType.CUSTOMER_PAYMENT,
            TransactionType.SUPPLIER_PAYMENT,
            TransactionType.CUSTOMER_DEPOSIT,
            TransactionType.DEPOSIT_APPLICATION,
            TransactionType.SALES_RETURN,
            TransactionType.SUPPLIER_RETURN,
        ) and not has_party:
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
    cost: Optional[Decimal] = None
    asset_name: Optional[str] = None
    useful_life_years: Optional[int] = None
    lender: Optional[str] = None
    lender_type: Optional[str] = None
    term_months: Optional[int] = None
    interest_amount: Optional[Decimal] = None
    loan_id: Optional[int] = None
    current_portion_amount: Optional[Decimal] = None
    linked_transaction_id: Optional[int] = None
    return_of_transaction_id: Optional[int] = None
    reversal_of_id: Optional[int] = None
    created_at: Optional[datetime] = None