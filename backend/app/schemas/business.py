import uuid
from decimal import Decimal
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class PartyOpeningBalance(BaseModel):
    party_name: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

    @field_validator("party_name")
    @classmethod
    def normalize_party_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("party_name cannot be blank")
        return cleaned


class OpeningInventoryItem(BaseModel):
    item_name: str = Field(min_length=1, max_length=120)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(gt=0, max_digits=14, decimal_places=4)

    @field_validator("item_name")
    @classmethod
    def normalize_item_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("item_name cannot be blank")
        return cleaned

class BusinessCreate(BaseModel):
    business_name: str
    owner_name: str
    contact: str
    business_type: str
    business_sub_type: Optional[str] = None
    location: str
    registration_status: Literal["registered", "unregistered"] = "unregistered"
    registration_number: Optional[str] = None
    years_of_operation: int
    main_products_services: Optional[str] = None
    currency: str = Field(default="USD", min_length=3, max_length=3, pattern="^[A-Z]{3}$")


class BusinessFinancialSettingsUpdate(BaseModel):
    currency: str = Field(min_length=3, max_length=3, pattern="^[A-Z]{3}$")


class BusinessOut(BusinessCreate):
    id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class BusinessWorkspaceOut(BusinessOut):
    has_opening_position: bool


class OpeningPositionCreate(BaseModel):
    entry_method: Literal["start_fresh", "historical", "import"]
    as_of_date: Optional[date] = None
    cash: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    bank_balance: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    mobile_wallet_balance: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    inventory: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    prepaid_expenses: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    accounts_receivable: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    fixed_assets: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    accumulated_depreciation: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    other_long_term_assets: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    outstanding_loans: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    short_term_bank_loans: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    short_term_borrowings: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    long_term_loans: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    # Months left to repay the long-term loans from the opening date; month-end uses it to move
    # the part due within 12 months to short-term loans.
    long_term_loans_term_months: Optional[int] = Field(default=None, ge=1, le=600)
    lease_obligations: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    accounts_payable: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    customer_deposits: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    accrued_expenses: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    taxes_payable: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    retained_earnings: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    owners_equity: Optional[Decimal] = None
    customer_receivables: list[PartyOpeningBalance] = Field(default_factory=list)
    customer_deposit_balances: list[PartyOpeningBalance] = Field(default_factory=list)
    supplier_payables: list[PartyOpeningBalance] = Field(default_factory=list)
    opening_inventory_items: list[OpeningInventoryItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_opening_equation_and_parties(self):
        assets = sum(
            (self.cash or Decimal("0"), self.bank_balance or Decimal("0"),
             self.mobile_wallet_balance or Decimal("0"), self.inventory or Decimal("0"),
             self.prepaid_expenses or Decimal("0"), self.accounts_receivable or Decimal("0"),
             self.fixed_assets or Decimal("0"), self.other_long_term_assets or Decimal("0")),
            Decimal("0"),
        )
        assets -= self.accumulated_depreciation or Decimal("0")
        liabilities = sum(
            (
                self.outstanding_loans or Decimal("0"),
                self.short_term_bank_loans or Decimal("0"),
                self.short_term_borrowings or Decimal("0"),
                self.long_term_loans or Decimal("0"),
                self.lease_obligations or Decimal("0"),
                self.accounts_payable or Decimal("0"),
                self.customer_deposits or Decimal("0"),
                self.accrued_expenses or Decimal("0"),
                self.taxes_payable or Decimal("0"),
            ),
            Decimal("0"),
        )
        equity = (self.owners_equity or Decimal("0")) + (
            self.retained_earnings or Decimal("0")
        )
        if self.owners_equity is not None and assets != liabilities + equity:
            raise ValueError("opening balances must satisfy assets = liabilities + owners_equity")
        if (self.long_term_loans or Decimal("0")) > 0 and self.long_term_loans_term_months is None:
            raise ValueError("enter the months left to repay the long-term loans")
        if not self.long_term_loans and self.long_term_loans_term_months is not None:
            raise ValueError("long_term_loans_term_months only applies when there are long-term loans")

        self._validate_party_allocations(
            self.customer_receivables, self.accounts_receivable, "customer_receivables"
        )
        self._validate_party_allocations(
            self.customer_deposit_balances,
            self.customer_deposits,
            "customer_deposit_balances",
        )
        self._validate_party_allocations(
            self.supplier_payables, self.accounts_payable, "supplier_payables"
        )
        item_keys = [item.item_name.casefold() for item in self.opening_inventory_items]
        if len(item_keys) != len(set(item_keys)):
            raise ValueError("opening_inventory_items cannot contain duplicate item names")
        if self.opening_inventory_items:
            item_total = sum(
                (item.quantity * item.unit_cost for item in self.opening_inventory_items),
                Decimal("0"),
            ).quantize(Decimal("0.01"))
            if item_total != (self.inventory or Decimal("0")):
                raise ValueError("opening inventory items must add up to the inventory value")
        return self

    @staticmethod
    def _validate_party_allocations(allocations, total, field_name: str) -> None:
        if not allocations:
            return
        keys = [" ".join(item.party_name.split()).casefold() for item in allocations]
        if len(keys) != len(set(keys)):
            raise ValueError(f"{field_name} cannot contain duplicate party names")
        allocated = sum((item.amount for item in allocations), Decimal("0"))
        if allocated != (total or Decimal("0")):
            account_name = field_name.removesuffix("_receivables").removesuffix("_payables")
            raise ValueError(
                f"{field_name} must add up to the opening account balance: "
                f"total ({allocated}) does not match the opening {account_name} "
                f"balance ({total or Decimal('0')})"
            )

class OpeningPositionOut(OpeningPositionCreate):
    id: uuid.UUID
    business_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)
