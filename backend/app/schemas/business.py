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
    location: str
    registration_status: Literal["registered", "unregistered"] = "unregistered"
    registration_number: Optional[str] = None
    years_of_operation: int
    main_products_services: Optional[str] = None


class BusinessOut(BusinessCreate):
    id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class OpeningPositionCreate(BaseModel):
    entry_method: Literal["start_fresh", "historical", "import"]
    as_of_date: Optional[date] = None
    cash: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    bank_balance: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    mobile_wallet_balance: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    inventory: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    accounts_receivable: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    fixed_assets: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    outstanding_loans: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    accounts_payable: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    owners_equity: Optional[Decimal] = None
    customer_receivables: list[PartyOpeningBalance] = Field(default_factory=list)
    supplier_payables: list[PartyOpeningBalance] = Field(default_factory=list)
    opening_inventory_items: list[OpeningInventoryItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_opening_equation_and_parties(self):
        assets = sum(
            (self.cash or Decimal("0"), self.bank_balance or Decimal("0"),
             self.mobile_wallet_balance or Decimal("0"), self.inventory or Decimal("0"),
             self.accounts_receivable or Decimal("0"), self.fixed_assets or Decimal("0")),
            Decimal("0"),
        )
        liabilities = (self.outstanding_loans or Decimal("0")) + (
            self.accounts_payable or Decimal("0")
        )
        if self.owners_equity is not None and assets != liabilities + self.owners_equity:
            raise ValueError("opening balances must satisfy assets = liabilities + owners_equity")

        self._validate_party_allocations(
            self.customer_receivables, self.accounts_receivable, "customer_receivables"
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
