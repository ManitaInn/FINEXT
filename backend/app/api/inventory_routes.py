from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.tables.account_balance import AccountName
from app.tables.business import Business
from app.tables.transaction import Transaction, TransactionType
from app.schemas.inventory import InventoryItemCreate, InventoryItemOut
from app.schemas.inventory import InventoryReconciliationCreate
from app.services import inventory
from app.services.accounting import (
    AccountingEquationError,
    apply_transaction,
    build_effects,
    get_balances,
)
from app.services.journal import record_journal_entry

router = APIRouter(prefix="/business", tags=["inventory"])


@router.get("/{business_id}/inventory-items", response_model=list[InventoryItemOut])
def list_inventory_items(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return inventory.list_items(db, business_id)


@router.post("/{business_id}/inventory-items", response_model=InventoryItemOut, status_code=201)
def add_opening_stock(
    business_id: UUID,
    payload: InventoryItemCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    """Assign part of the inventory value already on the books (e.g. from the opening
    position) to a named product so it can be sold. Does not change any account balance."""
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


@router.post("/{business_id}/inventory-reconciliation", response_model=InventoryItemOut)
def reconcile_inventory(
    business_id: UUID,
    payload: InventoryReconciliationCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    item = inventory.get_item(db, business_id, payload.item_name)
    if item is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if item.quantity <= 0:
        raise HTTPException(
            status_code=422,
            detail="This item has no current cost basis. Record a purchase before reconciling it.",
        )

    delta = payload.actual_quantity - item.quantity
    if delta == 0:
        raise HTTPException(status_code=422, detail="Actual quantity matches the recorded quantity")
    amount = (abs(delta) * item.average_unit_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Adjustment value rounds to zero")

    from app.schemas.transaction import TransactionCreate

    adjustment = TransactionCreate(
        transaction_date=date.today(),
        transaction_type=TransactionType.INVENTORY_ADJUSTMENT,
        amount=amount,
        item_name=item.item_name,
        quantity=delta,
        description=f"Stock adjustment: {payload.reason}",
    )
    try:
        apply_transaction(db, business_id, adjustment)
        transaction = Transaction(
            business_id=business_id,
            transaction_date=adjustment.transaction_date,
            transaction_type=adjustment.transaction_type.value,
            amount=amount,
            payment_method=None,
            item_name=item.item_name,
            quantity=delta,
            description=adjustment.description,
        )
        db.add(transaction)
        db.flush()
        record_journal_entry(
            db,
            business_id,
            transaction.transaction_date,
            build_effects(adjustment),
            description=adjustment.description,
            transaction_id=transaction.id,
        )
        db.commit()
        db.refresh(item)
        return item
    except (AccountingEquationError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc