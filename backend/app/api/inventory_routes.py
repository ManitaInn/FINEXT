from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.account_balance import AccountName
from app.models.business import Business
from app.schemas.inventory import InventoryItemCreate, InventoryItemOut
from app.services import inventory
from app.services.accounting import get_balances

router = APIRouter(prefix="/business", tags=["inventory"])


def _require_business(db: Session, business_id: UUID) -> None:
    if db.get(Business, business_id) is None:
        raise HTTPException(status_code=404, detail=f"Business {business_id} not found")


@router.get("/{business_id}/inventory-items", response_model=list[InventoryItemOut])
def list_inventory_items(business_id: UUID, db: Session = Depends(get_db)):
    _require_business(db, business_id)
    return inventory.list_items(db, business_id)


@router.post("/{business_id}/inventory-items", response_model=InventoryItemOut, status_code=201)
def add_opening_stock(business_id: UUID, payload: InventoryItemCreate, db: Session = Depends(get_db)):
    """Assign part of the inventory value already on the books (e.g. from the opening
    position) to a named product so it can be sold. Does not change any account balance."""
    _require_business(db, business_id)

    cost = (payload.quantity * payload.unit_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if cost <= 0:
        raise HTTPException(status_code=422, detail={"errors": ["Total cost rounds to zero."]})

    balances = get_balances(db, business_id)
    free = inventory.untracked_value(db, business_id, balances[AccountName.INVENTORY.value])
    if cost > free:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail={
                "errors": [
                    f"Stock value ({cost}) exceeds the inventory value not yet assigned to products "
                    f"({free}). New stock bought during trading should be recorded as an "
                    f"inventory_purchase instead."
                ]
            },
        )

    item = inventory.receive_stock(db, business_id, payload.item_name, payload.quantity, cost)
    db.commit()
    db.refresh(item)
    return item