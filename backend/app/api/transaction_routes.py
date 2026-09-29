from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.models.business import Business
from app.models.transaction import Transaction, TransactionType
from app.schemas.transaction import TransactionCreate, TransactionOut
from app.services import inventory
from app.services.accounting import (
    AccountingEquationError,
    apply_transaction,
    check_equation,
    ensure_balances,
    rebuild_derived_state,
    resolve_paid,
)
from app.services.validation import (
    BusinessNotFoundError,
    TransactionValidationError,
    validate_transaction,
)

router = APIRouter(prefix="/business", tags=["transactions"])


@router.post("/{business_id}/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(
    business_id: UUID,
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    try:
        validate_transaction(db, business_id, payload)
    except BusinessNotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except TransactionValidationError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail={"errors": exc.errors})

    try:
        cogs = apply_transaction(db, business_id, payload)  # updates stock and balances
        txn = Transaction(
            business_id=business_id,
            transaction_date=payload.transaction_date,
            transaction_type=payload.transaction_type.value,
            amount=payload.amount if payload.amount is not None else cogs,
            amount_paid=resolve_paid(payload),
            payment_method=payload.payment_method.value if payload.payment_method else None,
            to_account=payload.to_account.value if payload.to_account else None,
            item_name=inventory.clean_name(payload.item_name) if payload.item_name else None,
            quantity=payload.quantity,
            party_name=(payload.party_name or "").strip() or None,
            description=payload.description,
        )
        db.add(txn)
        db.commit()
    except AccountingEquationError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))

    db.refresh(txn)
    return txn


@router.get("/{business_id}/transactions", response_model=list[TransactionOut])
def list_transactions(
    business_id: UUID,
    transaction_type: Optional[TransactionType] = None,
    skip: int = 0,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    query = db.query(Transaction).filter(Transaction.business_id == business_id)
    if transaction_type is not None:
        query = query.filter(Transaction.transaction_type == transaction_type.value)
    return (
        query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.delete("/{business_id}/transactions/{transaction_id}", status_code=204)
def delete_transaction(
    business_id: UUID,
    transaction_id: int,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    transaction = (
        db.query(Transaction)
        .filter(Transaction.business_id == business_id, Transaction.id == transaction_id)
        .first()
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    try:
        all_transactions = (
            db.query(Transaction)
            .filter(Transaction.business_id == business_id)
            .order_by(Transaction.id.asc())
            .all()
        )
        remaining_transactions = [item for item in all_transactions if item.id != transaction.id]
        rebuild_derived_state(db, business_id, all_transactions, remaining_transactions)
        db.delete(transaction)
        db.commit()
    except (AccountingEquationError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{business_id}/balances")
def get_account_balances(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    rows = ensure_balances(db, business_id)
    if db.new:
        db.commit()
    balances = {name: row.balance for name, row in rows.items()}
    return {"balances": balances, "equation_balanced": check_equation(balances)}