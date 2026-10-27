from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.tables.account_balance import (
    ASSET_ACCOUNTS,
    LIABILITY_ACCOUNTS,
    AccountName as A,
    EXPENSE_ACCOUNTS,
)
from app.tables.business import Business
from app.tables.fixed_asset import FixedAsset
from app.tables.inventory_item import InventoryItem
from app.tables.journal_entry import JournalEntry
from app.tables.loan import LoanRecord
from app.tables.month_end_close import MonthEndClose
from app.tables.opening_position import OpeningPosition
from app.schemas.month_end import MonthEndCloseRequest
from app.services.accounting import check_equation, current_portion_account, ensure_balances
from app.services.journal import record_journal_entry
from app.services.loan_schedule import due_within_twelve_months

router = APIRouter(prefix="/business", tags=["month-end"])
ZERO = Decimal("0")
CENT = Decimal("0.01")
DEPRECIABLE_MONTHS = 12
ACCRUAL_REVERSAL_SOURCE = "accrual_reversal"


def _month_end(period: date) -> date:
    return date(period.year, period.month, monthrange(period.year, period.month)[1])


def _preview(db: Session, business_id: UUID, payload: MonthEndCloseRequest):
    close_date = _month_end(payload.period)
    if close_date > date.today():
        raise HTTPException(status_code=422, detail="Month-end period cannot be in the future")
    if (
        db.query(MonthEndClose.id)
        .filter(MonthEndClose.business_id == business_id, MonthEndClose.period == payload.period)
        .first()
    ):
        raise HTTPException(status_code=409, detail="This month has already been closed")
    last_period = (
        db.query(func.max(MonthEndClose.period))
        .filter(MonthEndClose.business_id == business_id)
        .scalar()
    )
    if last_period is not None and payload.period <= last_period:
        raise HTTPException(
            status_code=409,
            detail=f"Month-end periods must be closed in order; the latest close is {last_period}.",
        )

    balances = ensure_balances(db, business_id)
    effects: list[tuple[A, Decimal]] = []
    depreciation_items = []
    assets = (
        db.query(FixedAsset)
        .filter(
            FixedAsset.business_id == business_id,
            FixedAsset.active.is_(True),
            FixedAsset.purchase_date <= close_date,
        )
        .order_by(FixedAsset.purchase_date.asc(), FixedAsset.id.asc())
        .all()
    )
    for asset in assets:
        elapsed_months = (
            (payload.period.year - asset.purchase_date.year) * DEPRECIABLE_MONTHS
            + payload.period.month
            - asset.purchase_date.month
            + 1
        )
        total_months = asset.useful_life_years * DEPRECIABLE_MONTHS
        months_due = max(0, min(total_months, elapsed_months) - asset.months_depreciated)
        if months_due == 0:
            continue
        remaining_cost = Decimal(asset.cost) - Decimal(asset.accumulated_depreciation)
        monthly_amount = (Decimal(asset.cost) / total_months).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        amount = min(monthly_amount * months_due, remaining_cost).quantize(CENT)
        if months_due == total_months - asset.months_depreciated:
            amount = remaining_cost
        if amount <= ZERO:
            continue
        effects.extend(
            ((A.DEPRECIATION_EXPENSE, amount), (A.ACCUMULATED_DEPRECIATION, amount))
        )
        depreciation_items.append(
            {
                "asset_id": asset.id,
                "asset_name": asset.asset_name,
                "months": months_due,
                "amount": amount,
            }
        )

    # Starting equipment entered with the opening balances: its remaining value is spread over
    # the years it will still be used, starting the month after the opening date.
    opening_equipment_needs_life = None
    position = db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).first()
    opening_net = (
        Decimal(position.fixed_assets or 0) - Decimal(position.accumulated_depreciation or 0)
        if position is not None
        else ZERO
    )
    if position is not None and opening_net > ZERO:
        if not position.fixed_assets_useful_life_years:
            opening_equipment_needs_life = {"net_value": opening_net}
        else:
            start = (position.as_of_date or position.created_at.date()) + timedelta(days=1)
            total_months = position.fixed_assets_useful_life_years * DEPRECIABLE_MONTHS
            elapsed_months = (
                (payload.period.year - start.year) * DEPRECIABLE_MONTHS + payload.period.month - start.month + 1
            )
            done_months = position.opening_equipment_months_depreciated or 0
            done_amount = Decimal(position.opening_equipment_depreciated or 0)
            months_due = max(0, min(total_months, elapsed_months) - done_months)
            remaining = opening_net - done_amount
            if months_due and remaining > ZERO:
                monthly_amount = (opening_net / total_months).quantize(CENT, rounding=ROUND_HALF_UP)
                amount = min(monthly_amount * months_due, remaining).quantize(CENT)
                if months_due == total_months - done_months:
                    amount = remaining
                effects.extend(((A.DEPRECIATION_EXPENSE, amount), (A.ACCUMULATED_DEPRECIATION, amount)))
                depreciation_items.append(
                    {"asset_id": None, "asset_name": "Starting equipment", "months": months_due, "amount": amount}
                )

    accrual_items = []
    permitted_expenses = set(EXPENSE_ACCOUNTS) - {A.COGS}
    for adjustment in payload.accruals:
        if adjustment.account not in permitted_expenses:
            raise HTTPException(
                status_code=422,
                detail=f"{adjustment.account.value} is not an eligible accrued expense account",
            )
        effects.extend(
            ((adjustment.account, adjustment.amount), (A.ACCRUED_EXPENSES, adjustment.amount))
        )
        accrual_items.append(adjustment.model_dump())

    prepaid_items = []
    prepaid_total = sum((item.amount for item in payload.prepaid_releases), ZERO)
    if prepaid_total > balances[A.PREPAID_EXPENSES.value].balance:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Prepaid releases ({prepaid_total}) exceed the available prepaid balance "
                f"({balances[A.PREPAID_EXPENSES.value].balance})."
            ),
        )
    for adjustment in payload.prepaid_releases:
        if adjustment.account not in permitted_expenses:
            raise HTTPException(
                status_code=422,
                detail=f"{adjustment.account.value} is not an eligible prepaid expense account",
            )
        effects.extend(
            ((adjustment.account, adjustment.amount), (A.PREPAID_EXPENSES, -adjustment.amount))
        )
        prepaid_items.append(adjustment.model_dump())

    stock_items = []
    seen_stock_names = set()
    for count in payload.stock_counts:
        item = (
            db.query(InventoryItem)
            .filter(
                InventoryItem.business_id == business_id,
                InventoryItem.item_key == count.item_name.casefold(),
            )
            .first()
        )
        if item is None:
            raise HTTPException(status_code=404, detail=f"Inventory item '{count.item_name}' was not found")
        if item.item_key in seen_stock_names:
            raise HTTPException(status_code=422, detail="Duplicate stock-count item")
        seen_stock_names.add(item.item_key)
        delta_quantity = count.actual_quantity - item.quantity
        if delta_quantity == ZERO:
            continue
        if item.quantity <= ZERO:
            raise HTTPException(
                status_code=422,
                detail=f"Cannot value the stock-count adjustment for '{item.item_name}' without a current cost basis.",
            )
        amount = (
            abs(delta_quantity) * (Decimal(item.total_cost) / Decimal(item.quantity))
        ).quantize(CENT, rounding=ROUND_HALF_UP)
        if amount <= ZERO:
            continue
        value_delta = amount if delta_quantity > ZERO else -amount
        if Decimal(item.total_cost) + value_delta < ZERO:
            raise HTTPException(
                status_code=422,
                detail=f"Stock-count adjustment would create a negative cost basis for '{item.item_name}'.",
            )
        if delta_quantity > ZERO:
            effects.extend(((A.INVENTORY, amount), (A.COGS, -amount)))
        else:
            effects.extend(((A.INVENTORY, -amount), (A.COGS, amount)))
        stock_items.append(
            {
                "item_name": item.item_name,
                "recorded_quantity": item.quantity,
                "actual_quantity": count.actual_quantity,
                "quantity_delta": delta_quantity,
                "value_delta": value_delta,
            }
        )

    # System generated: the part of each long-term loan due within 12 months moves 2600 -> 2400.
    reclassification_items = []
    skipped_loans = []
    long_term_loans = (
        db.query(LoanRecord)
        .filter(
            LoanRecord.business_id == business_id,
            LoanRecord.account_name == A.LONG_TERM_LOANS.value,
        )
        .order_by(LoanRecord.start_date.asc(), LoanRecord.id.asc())
        .all()
    )
    for loan in long_term_loans:
        target = due_within_twelve_months(loan, close_date)
        if target is None:
            if loan.outstanding_balance > ZERO:
                skipped_loans.append(
                    {
                        "loan_id": loan.id,
                        "lender": loan.lender,
                        "reason": "no loan term recorded",
                        "start_date": loan.start_date,
                        "outstanding_balance": loan.outstanding_balance,
                    }
                )
            continue
        change = (target - Decimal(loan.current_portion or 0)).quantize(CENT)
        if change == ZERO:
            continue
        short_term = current_portion_account(loan)
        effects.extend(((A.LONG_TERM_LOANS, -change), (short_term, change)))
        reclassification_items.append(
            {
                "loan_id": loan.id,
                "lender": loan.lender,
                "from_account": A.LONG_TERM_LOANS.value,
                "to_account": short_term.value,
                "amount": change,
                "current_portion_after": target,
            }
        )

    projected = {name: Decimal(row.balance) for name, row in balances.items()}
    for account, delta in effects:
        projected[account.value] += delta
    if not check_equation(projected):
        raise HTTPException(status_code=409, detail="Month-end adjustments would unbalance the accounting equation")
    invalid_balances = [
        account.value
        for account in set(ASSET_ACCOUNTS) | set(LIABILITY_ACCOUNTS)
        if projected[account.value] < ZERO
    ]
    if invalid_balances:
        raise HTTPException(
            status_code=422,
            detail=f"Month-end adjustments would create negative balances: {', '.join(invalid_balances)}",
        )
    return {
        "period": payload.period,
        "close_date": close_date,
        "depreciation": depreciation_items,
        "accruals": accrual_items,
        "prepaid_releases": prepaid_items,
        "stock_count_adjustments": stock_items,
        "loan_reclassifications": reclassification_items,
        "loan_reclassifications_skipped": skipped_loans,
        "opening_equipment_needs_life": opening_equipment_needs_life,
        "journal_lines": [
            {"account": account.value, "change": delta}
            for account, delta in effects
            if delta
        ],
        "description": payload.description,
    }, effects


@router.post("/{business_id}/month-end/preview")
def preview_month_end(
    business_id: UUID,
    payload: MonthEndCloseRequest,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    preview, _ = _preview(db, business_id, payload)
    return preview


@router.post("/{business_id}/month-end/close", status_code=201)
def close_month(
    business_id: UUID,
    payload: MonthEndCloseRequest,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    preview, effects = _preview(db, business_id, payload)
    balances = ensure_balances(db, business_id)
    for account, delta in effects:
        balances[account.value].balance += delta
    for item in preview["depreciation"]:
        if item["asset_id"] is None:  # starting equipment, tracked on the opening position
            position = db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).one()
            position.opening_equipment_depreciated = Decimal(position.opening_equipment_depreciated or 0) + item["amount"]
            position.opening_equipment_months_depreciated = (position.opening_equipment_months_depreciated or 0) + item["months"]
            continue
        asset = db.query(FixedAsset).filter(FixedAsset.id == item["asset_id"]).one()
        asset.accumulated_depreciation += item["amount"]
        asset.months_depreciated += item["months"]
    for item in preview["stock_count_adjustments"]:
        inventory_item = (
            db.query(InventoryItem)
            .filter(
                InventoryItem.business_id == business_id,
                InventoryItem.item_key == item["item_name"].casefold(),
            )
            .one()
        )
        inventory_item.quantity = item["actual_quantity"]
        inventory_item.total_cost += item["value_delta"]
    for item in preview["loan_reclassifications"]:
        loan = db.query(LoanRecord).filter(LoanRecord.id == item["loan_id"]).one()
        loan.current_portion = (loan.current_portion or ZERO) + item["amount"]
    if not check_equation({name: row.balance for name, row in balances.items()}):
        db.rollback()
        raise HTTPException(status_code=409, detail="Month-end posting would unbalance the accounting equation")
    try:
        journal = (
            record_journal_entry(
                db,
                business_id,
                preview["close_date"],
                effects,
                description=payload.description or f"Month-end close {payload.period:%Y-%m}",
                source_type="month_end",
            )
            if effects
            else None
        )
        # Accruals reverse on the 1st of the next month, so the real bill recorded later
        # replaces the estimate instead of counting the same expense twice.
        reversal_effects = [
            effect
            for adjustment in payload.accruals
            for effect in (
                (adjustment.account, -adjustment.amount),
                (A.ACCRUED_EXPENSES, -adjustment.amount),
            )
        ]
        accrual_reversal = None
        if reversal_effects:
            for account, delta in reversal_effects:
                balances[account.value].balance += delta
            accrual_reversal = record_journal_entry(
                db,
                business_id,
                preview["close_date"] + timedelta(days=1),
                reversal_effects,
                description=f"Reversal of {payload.period:%Y-%m} accrued expenses",
                source_type=ACCRUAL_REVERSAL_SOURCE,
            )
        close = MonthEndClose(
            business_id=business_id,
            period=payload.period,
            journal_entry_id=journal.id if journal else None,
            details={
                "request": payload.model_dump(mode="json"),
                "accrual_reversal_journal_entry_id": accrual_reversal.id if accrual_reversal else None,
                "depreciation": [
                    {"asset_name": item["asset_name"], "months": item["months"], "amount": str(item["amount"])}
                    for item in preview["depreciation"]
                ],
                "stock_adjustments": [
                    {
                        "item_name": item["item_name"],
                        "actual_quantity": str(item["actual_quantity"]),
                        "quantity_delta": str(item["quantity_delta"]),
                        "value_delta": str(item["value_delta"]),
                    }
                    for item in preview["stock_count_adjustments"]
                ],
                "loan_reclassifications": [
                    {
                        "loan_id": item["loan_id"],
                        "lender": item["lender"],
                        "from_account": item["from_account"],
                        "to_account": item["to_account"],
                        "current_portion_change": str(item["amount"]),
                    }
                    for item in preview["loan_reclassifications"]
                ],
            },
        )
        db.add(close)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "closed": True,
        "period": payload.period,
        "journal_entry_id": journal.id if journal else None,
    }


@router.get("/{business_id}/month-end")
def list_month_end_closes(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    closes = (
        db.query(MonthEndClose)
        .filter(MonthEndClose.business_id == business_id)
        .order_by(MonthEndClose.period.desc())
        .all()
    )
    journal_ids = [close.journal_entry_id for close in closes if close.journal_entry_id is not None]
    journals = {
        entry.id: entry
        for entry in db.query(JournalEntry).filter(JournalEntry.id.in_(journal_ids or [-1])).all()
    }
    return [
        {
            "period": close.period,
            "closed_at": close.closed_at,
            "journal_entry_id": close.journal_entry_id,
            "details": close.details,
            # What the close posted, so a locked month can still be reviewed.
            "journal_lines": [
                {"account_name": line.account_name, "debit": line.debit, "credit": line.credit}
                for line in (journals[close.journal_entry_id].lines if close.journal_entry_id in journals else [])
            ],
        }
        for close in closes
    ]
