from calendar import monthrange
from datetime import date
from typing import Optional
from uuid import UUID

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.tables.business import Business
from app.tables.account_balance import ASSET_ACCOUNTS, LIABILITY_ACCOUNTS, AccountName as A
from app.tables.journal_entry import JournalEntry
from app.tables.fixed_asset import FixedAsset
from app.tables.loan import LoanRecord
from app.tables.month_end_close import MonthEndClose
from app.tables.transaction import PaymentMethod, Transaction, TransactionType
from app.schemas.transaction import TransactionCreate, TransactionOut
from app.services import inventory
from app.services.accounting import (
    current_portion_account,
    AccountingEquationError,
    apply_transaction,
    build_effects,
    check_equation,
    ensure_balances,
    rebuild_derived_state,
    resolve_paid,
    resolve_loan_account,
    _transaction_data,
)
from app.services.journal import record_journal_entry, reverse_journal_entry
from app.services.validation import (
    BusinessNotFoundError,
    TransactionValidationError,
    validate_transaction,
)

router = APIRouter(prefix="/business", tags=["transactions"])

CUSTOMER_SETTLEMENT_SOURCES = {TransactionType.SALE.value, TransactionType.PRODUCT_SALE.value}
SUPPLIER_SETTLEMENT_SOURCES = {
    TransactionType.OPERATING_EXPENSE.value,
    TransactionType.RENT.value,
    TransactionType.WAGES.value,
    TransactionType.UTILITIES.value,
    TransactionType.TRANSPORT.value,
    TransactionType.MARKETING.value,
    TransactionType.REPAIRS.value,
    TransactionType.FEES_LICENCES.value,
    TransactionType.OTHER_COST.value,
    TransactionType.INVENTORY_PURCHASE.value,
    TransactionType.STOCK_MATERIALS.value,
    TransactionType.GOODS_FOR_RESALE.value,
    TransactionType.FIXED_ASSET_PURCHASE.value,
    TransactionType.EQUIPMENT_PURCHASE.value,
}
STOCK_PURCHASE_TYPES = {TransactionType.INVENTORY_PURCHASE.value, TransactionType.STOCK_MATERIALS.value}


class SettlementRequest(BaseModel):
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    payment_method: Optional[PaymentMethod] = None
    transaction_date: Optional[date] = None


def _reversed_ids(db: Session, business_id) -> set[int]:
    return {
        row[0]
        for row in db.query(Transaction.reversal_of_id)
        .filter(
            Transaction.business_id == business_id,
            Transaction.reversal_of_id.isnot(None),
        )
        .all()
    }


def _active_linked(db: Session, business_id, column, source_id: int) -> list[Transaction]:
    reversed_ids = _reversed_ids(db, business_id)
    return [
        row
        for row in db.query(Transaction)
        .filter(
            Transaction.business_id == business_id,
            column == source_id,
            Transaction.reversal_of_id.is_(None),
        )
        .all()
        if row.id not in reversed_ids
    ]


def _open_item_remaining(db: Session, business_id, source: Transaction) -> Decimal:
    """Unpaid amount still open on one credit sale or bill (after payments and credit returns)."""
    originally_paid = source.amount if source.amount_paid is None else source.amount_paid
    settled = sum(
        (row.amount for row in _active_linked(db, business_id, Transaction.linked_transaction_id, source.id)),
        Decimal("0"),
    )
    credited = sum(
        (
            row.amount
            for row in _active_linked(db, business_id, Transaction.return_of_transaction_id, source.id)
            if row.payment_method is None
        ),
        Decimal("0"),
    )
    return source.amount - originally_paid - settled - credited


@router.post("/{business_id}/transactions/preview")
def preview_transaction(
    business_id: UUID,
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    """What saving this entry would record, without saving it.

    Runs exactly the same checks and posting rules as saving, then rolls everything back,
    so the preview can never disagree with what is actually recorded.
    """
    return _post_transaction(business_id, payload, db, preview=True)


@router.post("/{business_id}/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(
    business_id: UUID,
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return _post_transaction(business_id, payload, db)


def _post_transaction(business_id: UUID, payload: TransactionCreate, db: Session, preview: bool = False):
    payload.loan_account = None
    latest_close = (
        db.query(MonthEndClose.period)
        .filter(MonthEndClose.business_id == business_id)
        .order_by(MonthEndClose.period.desc())
        .first()
    )
    if latest_close is not None:
        closed_through = date(
            latest_close.period.year,
            latest_close.period.month,
            monthrange(latest_close.period.year, latest_close.period.month)[1],
        )
        if payload.transaction_date <= closed_through:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Transactions cannot be posted into a closed period (through {closed_through}).",
            )
    if payload.linked_transaction_id is not None:
        linked_source = (
            db.query(Transaction)
            .filter(
                Transaction.business_id == business_id,
                Transaction.id == payload.linked_transaction_id,
            )
            .first()
        )
        expected_settlement = None
        if linked_source is not None and linked_source.transaction_type in CUSTOMER_SETTLEMENT_SOURCES:
            expected_settlement = TransactionType.CUSTOMER_PAYMENT
        elif linked_source is not None and linked_source.transaction_type in SUPPLIER_SETTLEMENT_SOURCES:
            expected_settlement = TransactionType.SUPPLIER_PAYMENT
        if (
            linked_source is None
            or linked_source.reversal_of_id is not None
            or linked_source.id in _reversed_ids(db, business_id)
            or payload.transaction_type != expected_settlement
            or (payload.party_name or "").strip().casefold()
            != (linked_source.party_name or "").strip().casefold()
        ):
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["Settlement link must match an eligible transaction and party."]},
            )
        # Mark as paid: partial payments allowed, but never more than the open balance.
        remaining = _open_item_remaining(db, business_id, linked_source)
        if payload.amount > remaining:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={
                    "errors": [
                        f"Payment ({payload.amount}) exceeds the open balance on this item ({remaining})."
                    ]
                },
            )
    if payload.transaction_type == TransactionType.SALES_RETURN:
        original_sale = (
            db.query(Transaction)
            .filter(
                Transaction.business_id == business_id,
                Transaction.id == payload.return_of_transaction_id,
            )
            .first()
        )
        if (
            original_sale is None
            or original_sale.reversal_of_id is not None
            or db.query(Transaction.id)
            .filter(Transaction.business_id == business_id, Transaction.reversal_of_id == original_sale.id)
            .first()
            is not None
            or original_sale.transaction_type
            not in {TransactionType.SALE.value, TransactionType.PRODUCT_SALE.value}
        ):
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["A sales return must reference an active sale in this business."]},
            )
        if (payload.party_name or "").strip().casefold() != (original_sale.party_name or "").strip().casefold():
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["The sales return customer must match the original sale."]},
            )
        related_returns = (
            db.query(Transaction)
            .filter(
                Transaction.business_id == business_id,
                Transaction.return_of_transaction_id == original_sale.id,
            )
            .all()
        )
        reversed_return_ids = {
            row.reversal_of_id for row in related_returns if row.reversal_of_id is not None
        }
        active_returns = [
            row for row in related_returns
            if row.reversal_of_id is None and row.id not in reversed_return_ids
        ]
        previously_paid = (
            original_sale.amount
            if original_sale.amount_paid is None
            else original_sale.amount_paid
        )
        if payload.payment_method is None:
            maximum = _open_item_remaining(db, business_id, original_sale)
            error = "Credit notes cannot exceed the outstanding amount on the original sale."
        else:
            previously_paid += sum(
                (
                    row.amount
                    for row in _active_linked(
                        db, business_id, Transaction.linked_transaction_id, original_sale.id
                    )
                ),
                Decimal("0"),
            )
            previous_refunds = sum(
                (row.amount for row in active_returns if row.payment_method is not None),
                Decimal("0"),
            )
            maximum = previously_paid - previous_refunds
            error = "Refunds cannot exceed the amount paid on the original sale."
        if payload.amount > maximum:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": [error]},
            )
        if payload.item_name:
            if (
                original_sale.transaction_type != TransactionType.PRODUCT_SALE.value
                or payload.item_name.strip().casefold()
                != (original_sale.item_name or "").strip().casefold()
                or original_sale.quantity is None
            ):
                db.rollback()
                raise HTTPException(
                    status_code=422,
                    detail={"errors": ["Returned stock must match the product on the original sale."]},
                )
            returned_quantity = sum(
                (row.quantity or Decimal("0") for row in active_returns),
                Decimal("0"),
            )
            returned_cost = sum(
                (row.cost or Decimal("0") for row in active_returns),
                Decimal("0"),
            )
            if payload.quantity + returned_quantity > original_sale.quantity:
                db.rollback()
                raise HTTPException(
                    status_code=422,
                    detail={"errors": ["Returned quantity exceeds the original sale quantity."]},
                )
            if original_sale.cost is None or payload.cost + returned_cost > original_sale.cost:
                db.rollback()
                raise HTTPException(
                    status_code=422,
                    detail={"errors": ["Returned stock cost exceeds the original sale cost."]},
                )
        elif payload.cost is not None or payload.quantity is not None:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["Restocking details require a matching product sale."]},
            )
    if payload.transaction_type == TransactionType.SUPPLIER_RETURN:
        original_purchase = (
            db.query(Transaction)
            .filter(
                Transaction.business_id == business_id,
                Transaction.id == payload.return_of_transaction_id,
            )
            .first()
        )
        if (
            original_purchase is None
            or original_purchase.reversal_of_id is not None
            or original_purchase.id in _reversed_ids(db, business_id)
            or original_purchase.transaction_type not in STOCK_PURCHASE_TYPES
        ):
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["A supplier return must reference an active stock purchase in this business."]},
            )
        if (
            (payload.party_name or "").strip().casefold()
            != (original_purchase.party_name or "").strip().casefold()
            or inventory.item_key(payload.item_name) != inventory.item_key(original_purchase.item_name or "")
        ):
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["The supplier and item must match the original purchase."]},
            )
        previous_returns = _active_linked(
            db, business_id, Transaction.return_of_transaction_id, original_purchase.id
        )
        returned_amount = sum((row.amount for row in previous_returns), Decimal("0"))
        returned_quantity = sum((row.quantity or Decimal("0") for row in previous_returns), Decimal("0"))
        errors = []
        if payload.amount + returned_amount > original_purchase.amount:
            errors.append("Supplier returns cannot exceed the original purchase amount.")
        if payload.quantity + returned_quantity > original_purchase.quantity:
            errors.append("Returned quantity exceeds the original purchase quantity.")
        if payload.payment_method is None and payload.amount > _open_item_remaining(
            db, business_id, original_purchase
        ):
            errors.append("A supplier credit cannot exceed the unpaid amount on the original purchase.")
        if errors:
            db.rollback()
            raise HTTPException(status_code=422, detail={"errors": errors})
    if payload.transaction_type == TransactionType.LOAN_RECEIVED:
        payload.loan_account = resolve_loan_account(
            payload.lender_type, payload.term_months
        ).value
    elif payload.transaction_type == TransactionType.LOAN_REPAYMENT:
        loan = (
            db.query(LoanRecord)
            .filter(
                LoanRecord.business_id == business_id,
                LoanRecord.id == payload.loan_id,
            )
            .first()
        )
        if loan is None:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": ["Loan record was not found for this business."]},
            )
        payload.loan_account = loan.account_name
        principal = payload.amount - (payload.interest_amount or Decimal("0"))
        current_portion = loan.current_portion or Decimal("0")
        payload.current_portion_amount = min(principal, current_portion) if current_portion > 0 else None
        payload.current_portion_account = current_portion_account(loan).value

    if payload.transaction_type == TransactionType.PRODUCT_SALE and payload.item_name:
        item = inventory.get_item(db, business_id, payload.item_name)
        if item is None:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"errors": [f"No stock recorded for '{payload.item_name}'."]},
            )
        if payload.quantity is not None and payload.quantity <= item.quantity:
            inventory_cost = inventory.compute_cogs(item, payload.quantity)
            if payload.cost is not None and payload.cost != inventory_cost:
                db.rollback()
                raise HTTPException(
                    status_code=422,
                    detail={
                        "errors": [
                            f"Cost for tracked stock must equal its weighted-average cost ({inventory_cost})."
                        ]
                    },
                )
            payload.cost = inventory_cost

    # A sale without a tracked item carries no cost of its own: goods bought for resale are
    # counted as cost of goods sold when they are bought, so estimating one here would count
    # the same cost twice. An explicit cost is still accepted when opening stock is on hand.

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
            cost=payload.cost,
            asset_name=(payload.asset_name or "").strip() or None,
            useful_life_years=payload.useful_life_years,
            lender=(payload.lender or "").strip() or None,
            lender_type=payload.lender_type,
            term_months=payload.term_months,
            interest_amount=payload.interest_amount,
            loan_id=payload.loan_id,
            loan_account=payload.loan_account,
            current_portion_amount=payload.current_portion_amount,
            linked_transaction_id=payload.linked_transaction_id,
            return_of_transaction_id=payload.return_of_transaction_id,
        )
        db.add(txn)
        db.flush()
        if payload.transaction_type == TransactionType.EQUIPMENT_PURCHASE:
            db.add(
                FixedAsset(
                    business_id=business_id,
                    origin_transaction_id=txn.id,
                    asset_name=(payload.asset_name or "").strip(),
                    cost=payload.amount,
                    useful_life_years=payload.useful_life_years,
                    purchase_date=payload.transaction_date,
                )
            )
        if payload.transaction_type == TransactionType.LOAN_RECEIVED:
            db.add(
                LoanRecord(
                    business_id=business_id,
                    origin_transaction_id=txn.id,
                    lender=(payload.lender or "Legacy loan").strip(),
                    lender_type=payload.lender_type,
                    term_months=payload.term_months,
                    account_name=payload.loan_account or A.LOANS.value,
                    principal=payload.amount,
                    outstanding_balance=payload.amount,
                    start_date=payload.transaction_date,
                )
            )
        effects = build_effects(payload, cogs)
        record_journal_entry(
            db,
            business_id,
            txn.transaction_date,
            effects,
            description=payload.description,
            transaction_id=txn.id,
        )
        if preview:
            db.rollback()  # nothing is saved
            return {
                "amount": payload.amount if payload.amount is not None else cogs,
                "lines": [{"account": account.value, "change": delta} for account, delta in effects],
            }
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
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    skip: int = 0,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    query = db.query(Transaction).filter(Transaction.business_id == business_id)
    if transaction_type is not None:
        query = query.filter(Transaction.transaction_type == transaction_type.value)
    if start_date is not None:
        query = query.filter(Transaction.transaction_date >= start_date)
    if end_date is not None:
        query = query.filter(Transaction.transaction_date <= end_date)
    return (
        query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.delete("/{business_id}/transactions/{transaction_id}", status_code=405)
def delete_transaction(
    business_id: UUID,
    transaction_id: int,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    raise HTTPException(
        status_code=405,
        detail="Posted transactions cannot be deleted. Use the reverse transaction action instead.",
    )


@router.post("/{business_id}/transactions/{transaction_id}/reverse", status_code=201)
def reverse_transaction(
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
    if transaction.reversal_of_id is not None:
        raise HTTPException(status_code=409, detail="A reversal entry cannot be reversed")
    if (
        db.query(Transaction.id)
        .filter(
            Transaction.business_id == business_id,
            Transaction.reversal_of_id == transaction.id,
        )
        .first()
        is not None
    ):
        raise HTTPException(status_code=409, detail="Transaction has already been reversed")
    latest_close = (
        db.query(MonthEndClose.period)
        .filter(MonthEndClose.business_id == business_id)
        .order_by(MonthEndClose.period.desc())
        .first()
    )
    if latest_close is not None:
        closed_through = date(
            latest_close.period.year,
            latest_close.period.month,
            monthrange(latest_close.period.year, latest_close.period.month)[1],
        )
        if transaction.transaction_date <= closed_through:
            raise HTTPException(
                status_code=409,
                detail=f"Transactions in a closed period (through {closed_through}) cannot be reversed.",
            )
    asset = (
        db.query(FixedAsset)
        .filter(FixedAsset.origin_transaction_id == transaction.id)
        .first()
    )
    if asset is not None and asset.months_depreciated:
        raise HTTPException(
            status_code=409,
            detail="An asset with posted depreciation cannot be reversed. Post an adjustment instead.",
        )

    try:
        original_entry = (
            db.query(JournalEntry)
            .filter(JournalEntry.business_id == business_id, JournalEntry.transaction_id == transaction.id)
            .first()
        )
        if original_entry is None:
            data = _transaction_data(transaction)
            cogs = transaction.amount if data.transaction_type == TransactionType.INVENTORY_SOLD else None
            original_entry = record_journal_entry(
                db,
                business_id,
                transaction.transaction_date,
                build_effects(data, cogs),
                description=transaction.description,
                transaction_id=transaction.id,
            )

        all_transactions = (
            db.query(Transaction)
            .filter(Transaction.business_id == business_id)
            .order_by(Transaction.id.asc())
            .all()
        )
        reversed_ids = {
            item.reversal_of_id for item in all_transactions if item.reversal_of_id is not None
        }
        active_transactions = [
            item
            for item in all_transactions
            if item.reversal_of_id is None
            and item.id not in reversed_ids
            and item.id != transaction.id
        ]
        rebuild_derived_state(db, business_id, active_transactions, active_transactions)
        balances = {name: row.balance for name, row in ensure_balances(db, business_id).items()}
        negative_assets = [
            account.value
            for account in ASSET_ACCOUNTS
            if account != A.ACCUMULATED_DEPRECIATION
            and balances[account.value] < 0
        ]
        negative_liabilities = [
            account.value for account in LIABILITY_ACCOUNTS if balances[account.value] < 0
        ]
        if negative_assets or negative_liabilities:
            raise ValueError(
                "Reversal would create negative account balances: "
                + ", ".join(negative_assets + negative_liabilities)
            )

        reversal = Transaction(
            business_id=business_id,
            # Same date as the original: its month is still open (closed months can't be
            # reversed), so the mistake disappears from that month instead of moving.
            transaction_date=transaction.transaction_date,
            transaction_type=transaction.transaction_type,
            amount=transaction.amount,
            amount_paid=transaction.amount_paid,
            payment_method=transaction.payment_method,
            to_account=transaction.to_account,
            item_name=transaction.item_name,
            quantity=transaction.quantity,
            party_name=transaction.party_name,
            description=f"Reversal of transaction {transaction.id}",
            cost=transaction.cost,
            asset_name=transaction.asset_name,
            useful_life_years=transaction.useful_life_years,
            lender=transaction.lender,
            lender_type=transaction.lender_type,
            term_months=transaction.term_months,
            interest_amount=transaction.interest_amount,
            loan_id=transaction.loan_id,
            loan_account=transaction.loan_account,
            current_portion_amount=transaction.current_portion_amount,
            linked_transaction_id=transaction.linked_transaction_id,
            return_of_transaction_id=transaction.return_of_transaction_id,
            reversal_of_id=transaction.id,
        )
        db.add(reversal)
        db.flush()
        reverse_journal_entry(
            db,
            original_entry,
            transaction_id=reversal.id,
            entry_date=reversal.transaction_date,
            description=reversal.description,
        )
        db.commit()
    except (AccountingEquationError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    db.refresh(reversal)
    return TransactionOut.model_validate(reversal)


@router.post(
    "/{business_id}/transactions/{transaction_id}/settle",
    response_model=TransactionOut,
    status_code=201,
)
def settle_transaction(
    business_id: UUID,
    transaction_id: int,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
    request: Optional[SettlementRequest] = None,
):
    """Mark as paid: settles all of the open balance, or part of it when `amount` is given."""
    request = request or SettlementRequest()
    source = (
        db.query(Transaction)
        .filter(Transaction.business_id == business_id, Transaction.id == transaction_id)
        .first()
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if source.reversal_of_id is not None:
        raise HTTPException(status_code=409, detail="A reversal entry cannot be settled")
    if source.transaction_type in CUSTOMER_SETTLEMENT_SOURCES:
        settlement_type = TransactionType.CUSTOMER_PAYMENT
    elif source.transaction_type in SUPPLIER_SETTLEMENT_SOURCES:
        settlement_type = TransactionType.SUPPLIER_PAYMENT
    else:
        raise HTTPException(
            status_code=409,
            detail="This transaction does not have a settleable customer or supplier balance",
        )

    remaining = _open_item_remaining(db, business_id, source)
    if remaining <= 0:
        raise HTTPException(
            status_code=409, detail="This transaction has no remaining amount to settle"
        )
    amount = request.amount or remaining
    if amount > remaining:
        raise HTTPException(
            status_code=422,
            detail={"errors": [f"Payment ({amount}) exceeds the open balance on this item ({remaining})."]},
        )

    settlement = TransactionCreate(
        transaction_date=request.transaction_date or date.today(),
        transaction_type=settlement_type,
        amount=amount,
        payment_method=request.payment_method
        or PaymentMethod(source.payment_method or PaymentMethod.BANK.value),
        party_name=source.party_name,
        description=f"Settlement of transaction {source.id}",
        linked_transaction_id=source.id,
    )
    return create_transaction(business_id, settlement, db, _business)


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


@router.get("/{business_id}/journal-entries")
def list_journal_entries(
    business_id: UUID,
    skip: int = 0,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    entries = (
        db.query(JournalEntry)
        .filter(JournalEntry.business_id == business_id)
        .order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": entry.id,
            "entry_date": entry.entry_date,
            "source_type": entry.source_type,
            "transaction_id": entry.transaction_id,
            "reversal_of_id": entry.reversal_of_id,
            "description": entry.description,
            "lines": [
                {
                    "account_code": line.account_code,
                    "account_name": line.account_name,
                    "debit": line.debit,
                    "credit": line.credit,
                }
                for line in entry.lines
            ],
        }
        for entry in entries
    ]


@router.get("/{business_id}/loans")
def list_loans(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    loans = (
        db.query(LoanRecord)
        .filter(LoanRecord.business_id == business_id, LoanRecord.outstanding_balance > 0)
        .order_by(LoanRecord.start_date.asc(), LoanRecord.id.asc())
        .all()
    )
    return [_loan_out(loan) for loan in loans]


def _loan_out(loan: LoanRecord) -> dict:
    return {
        "id": loan.id,
        "lender": loan.lender,
        "lender_type": loan.lender_type,
        "term_months": loan.term_months,
        "account_name": loan.account_name,
        "principal": loan.principal,
        "outstanding_balance": loan.outstanding_balance,
        "current_portion": loan.current_portion,
        "start_date": loan.start_date,
    }


class LoanTermUpdate(BaseModel):
    term_months: int = Field(ge=1, le=600)


@router.patch("/{business_id}/loans/{loan_id}")
def set_loan_term(
    business_id: UUID,
    loan_id: int,
    payload: LoanTermUpdate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    """Record the repayment term of a loan entered without one (e.g. an opening balance).

    The term counts from the loan's start date. A loan that already has a term keeps it,
    because month-end reclassifications were based on that schedule.
    """
    loan = (
        db.query(LoanRecord)
        .filter(LoanRecord.business_id == business_id, LoanRecord.id == loan_id)
        .first()
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Loan record was not found for this business.")
    if loan.term_months is not None:
        raise HTTPException(status_code=409, detail="This loan already has a repayment term.")
    loan.term_months = payload.term_months
    db.commit()
    db.refresh(loan)
    return _loan_out(loan)