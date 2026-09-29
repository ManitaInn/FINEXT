import uuid
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_business_access
from app.models.auth import BusinessMembership, User
from app.models.business import Business
from app.models.opening_position import OpeningPosition
from app.models.party_balance import PartyBalance
from app.services import inventory
from app.schemas.business import (
    BusinessCreate,
    BusinessOut,
    OpeningPositionCreate,
    OpeningPositionOut,
    PartyOpeningBalance,
)

router = APIRouter(prefix="/business", tags=["business"])


def _opening_position_output(db: Session, position: OpeningPosition) -> OpeningPositionOut:
    rows = (
        db.query(PartyBalance)
        .filter(PartyBalance.business_id == position.business_id, PartyBalance.opening_balance > 0)
        .all()
    )
    response = OpeningPositionOut.model_validate(position)
    return response.model_copy(
        update={
            "customer_receivables": [
                PartyOpeningBalance(party_name=row.party_name, amount=row.opening_balance)
                for row in rows
                if row.party_type == "customer"
            ],
            "supplier_payables": [
                PartyOpeningBalance(party_name=row.party_name, amount=row.opening_balance)
                for row in rows
                if row.party_type == "supplier"
            ],
        }
    )


@router.post("/", response_model=BusinessOut)
def create_business(
    payload: BusinessCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    business = Business(**payload.model_dump())
    db.add(business)
    db.flush()
    db.add(BusinessMembership(user_id=current_user.id, business_id=business.id))
    db.commit()
    db.refresh(business)
    return business


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(business: Business = Depends(require_business_access)):
    return business


@router.post("/{business_id}/opening-position", response_model=OpeningPositionOut)
def create_opening_position(
    business_id: uuid.UUID,
    payload: OpeningPositionCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_business_access),
):
    return save_opening_position(db, business_id, payload)


def save_opening_position(
    db: Session, business_id: uuid.UUID, payload: OpeningPositionCreate
) -> OpeningPositionOut:
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    existing = (
        db.query(OpeningPosition)
        .filter(OpeningPosition.business_id == business_id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400, detail="Opening position already set for this business"
        )

    allocations = payload.model_dump(include={"customer_receivables", "supplier_payables"})
    position_values = payload.model_dump(
        exclude=set(allocations) | {"opening_inventory_items"}
    )
    if position_values["owners_equity"] is None:
        assets = sum(
            (
                position_values[field] or Decimal("0")
                for field in (
                    "cash",
                    "bank_balance",
                    "mobile_wallet_balance",
                    "inventory",
                    "accounts_receivable",
                    "fixed_assets",
                )
            ),
            Decimal("0"),
        )
        liabilities = (position_values["outstanding_loans"] or Decimal("0")) + (
            position_values["accounts_payable"] or Decimal("0")
        )
        position_values["owners_equity"] = assets - liabilities
    position = OpeningPosition(
        business_id=business_id,
        **position_values,
    )
    db.add(position)
    for party_type, field_name in (
        ("customer", "customer_receivables"),
        ("supplier", "supplier_payables"),
    ):
        for allocation in allocations[field_name]:
            db.add(
                PartyBalance(
                    business_id=business_id,
                    party_type=party_type,
                    party_name=allocation["party_name"],
                    party_key=" ".join(allocation["party_name"].split()).casefold(),
                    opening_balance=allocation["amount"],
                    balance=allocation["amount"],
                )
            )
    for item in payload.opening_inventory_items:
        inventory.receive_stock(
            db,
            business_id,
            item.item_name,
            item.quantity,
            (item.quantity * item.unit_cost).quantize(Decimal("0.01")),
        )
    db.commit()
    db.refresh(position)
    return _opening_position_output(db, position)


@router.get("/{business_id}/opening-position", response_model=OpeningPositionOut)
def get_opening_position(
    business_id: uuid.UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_business_access),
):
    position = (
        db.query(OpeningPosition)
        .filter(OpeningPosition.business_id == business_id)
        .first()
    )
    if not position:
        raise HTTPException(status_code=404, detail="Opening position not found")
    return _opening_position_output(db, position)
