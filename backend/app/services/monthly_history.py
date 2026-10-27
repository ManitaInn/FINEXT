"""Builds month-by-month financial snapshots for the future-risk model.

Each snapshot has: month, revenue, net_income, cash, operating_cash_flow,
accounts_payable, debt, equity  (oldest -> newest).

How balances are found: we start from TODAY's balances and walk BACKWARD,
undoing the effect of each month's transactions. Month-end balances therefore
always tie back to the current balance sheet, and no opening position is needed.

Only COMPLETE months are returned by default. A half-finished month would show
artificially low revenue and cash flow and trigger false risk signals.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy.orm import Session

from app.tables.account_balance import AccountName
from app.services.accounting import ensure_balances
from app.services.financial_statements import _list_transactions, build_balance_sheet

ZERO = Decimal("0")
FIELDS = ("revenue", "net_income", "ocf", "cash", "ap", "debt", "equity")


def _d(value) -> Decimal:
    return Decimal(str(value or 0))


def _cash_paid(txn) -> Decimal:
    """Cash that actually moved. A missing amount_paid means fully paid, which is
    how accounting.resolve_paid treats it."""
    paid = getattr(txn, "amount_paid", None)
    return _d(txn.amount) if paid is None else _d(paid)


def _effects(txn) -> dict[str, Decimal]:
    """Effect of one transaction on revenue, profit, cash and balances.
    Mirrors the classification used in build_cash_flow_statement."""
    kind = txn.transaction_type
    amount = _d(txn.amount)
    paid = _cash_paid(txn)
    e = {f: ZERO for f in FIELDS}

    if kind in {"sale", "product_sale"}:
        e["revenue"] = amount
        cost = _d(getattr(txn, "cost", None)) if kind == "product_sale" else ZERO
        e["net_income"] = amount - cost
        e["equity"] = amount - cost
        e["ocf"] = paid
        e["cash"] = paid
    elif kind in {"customer_payment", "customer_deposit"}:
        e["ocf"] = paid
        e["cash"] = paid
    elif kind == "other_income":
        e["revenue"] = amount
        e["net_income"] = amount
        e["equity"] = amount
        e["ocf"] = paid
        e["cash"] = paid
    elif kind in {
        "operating_expense", "rent", "wages", "utilities", "transport", "marketing",
        "repairs", "fees_licences", "other_cost", "goods_for_resale",
    }:
        e["net_income"] = -amount
        e["equity"] = -amount
        e["ocf"] = -paid
        e["cash"] = -paid
        e["ap"] = amount - paid
    elif kind in {"inventory_purchase", "stock_materials"}:
        e["ocf"] = -paid
        e["cash"] = -paid
        e["ap"] = amount - paid
    elif kind == "inventory_sold":  # amount = COGS
        e["net_income"] = -amount
        e["equity"] = -amount
    elif kind == "supplier_payment":
        e["ocf"] = -paid
        e["cash"] = -paid
        e["ap"] = -paid
    elif kind == "supplier_return":
        if getattr(txn, "payment_method", None):
            e["ocf"] = amount
            e["cash"] = amount
        else:
            e["ap"] = -amount
    elif kind in {"fixed_asset_purchase", "equipment_purchase"}:
        e["cash"] = -paid
        e["ap"] = amount - paid
    elif kind == "loan_received":
        e["cash"] = paid
        e["debt"] = amount
    elif kind == "loan_repayment":
        interest = _d(getattr(txn, "interest_amount", None))
        e["cash"] = -paid
        e["debt"] = -(amount - interest)
        e["net_income"] = -interest
        e["equity"] = -interest
        e["ocf"] = -interest
    elif kind == "loan_interest_payment":
        e["net_income"] = -amount
        e["equity"] = -amount
        e["ocf"] = -paid
        e["cash"] = -paid
    elif kind in {"owner_contribution", "owner_capital"}:
        e["cash"] = paid
        e["equity"] = amount
    elif kind in {"owner_withdrawal", "owner_drawings"}:
        e["cash"] = -paid
        e["equity"] = -amount
    elif kind == "income_tax":
        e["cash"] = -paid
        e["ocf"] = -paid
        e["net_income"] = -amount
        e["equity"] = -amount
    elif kind == "inventory_adjustment":
        # Stock-count differences adjust cost of goods sold without affecting cash.
        quantity = _d(getattr(txn, "quantity", None))
        if quantity > 0:
            e["net_income"] = amount
            e["equity"] = amount
        else:
            e["net_income"] = -amount
            e["equity"] = -amount
    # transfer: moves money between the business's own accounts, so no net effect
    return e


def _idx(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def _label(idx: int) -> str:
    return f"{idx // 12}-{idx % 12 + 1:02d}"


def build_monthly_history(
    transactions: Iterable[Any],
    current: dict[str, Decimal],
    today: date | None = None,
    include_current_month: bool = False,
) -> list[dict[str, Any]]:
    """current = today's balances: cash, accounts_payable, debt, equity."""
    today = today or date.today()
    last_idx = _idx(today.year, today.month) - (0 if include_current_month else 1)

    totals: dict[int, dict[str, Decimal]] = defaultdict(lambda: {f: ZERO for f in FIELDS})
    for txn in transactions:
        d = txn.transaction_date
        month_totals = totals[_idx(d.year, d.month)]
        effects = _effects(txn)
        if getattr(txn, "reversal_of_id", None) is not None:
            effects = {field: -value for field, value in effects.items()}
        for field, value in effects.items():
            month_totals[field] += value

    if not totals:
        return []
    first_idx = min(totals)
    if first_idx > last_idx:
        return []

    # Effects that happened AFTER the last month we report (e.g. the current month).
    after = {f: ZERO for f in FIELDS}
    for idx, month_totals in totals.items():
        if idx > last_idx:
            for f in FIELDS:
                after[f] += month_totals[f]

    snapshots = []
    for idx in range(last_idx, first_idx - 1, -1):
        month_totals = totals.get(idx, {f: ZERO for f in FIELDS})
        snapshots.append(
            {
                "month": _label(idx),
                "revenue": float(month_totals["revenue"]),
                "net_income": float(month_totals["net_income"]),
                "operating_cash_flow": float(month_totals["ocf"]),
                "cash": float(_d(current["cash"]) - after["cash"]),
                "accounts_payable": float(_d(current["accounts_payable"]) - after["ap"]),
                "debt": float(_d(current["debt"]) - after["debt"]),
                "equity": float(_d(current["equity"]) - after["equity"]),
            }
        )
        for f in FIELDS:
            after[f] += month_totals[f]

    snapshots.reverse()
    return snapshots


def get_monthly_history(db: Session, business_id, today: date | None = None) -> list[dict[str, Any]]:
    """Database entry point used by risk_analysis."""
    balances = ensure_balances(db, business_id)

    def bal(name: AccountName) -> Decimal:
        row = balances.get(name.value)
        return _d(getattr(row, "balance", ZERO)) if row is not None else ZERO

    current = {
        "cash": bal(AccountName.CASH) + bal(AccountName.BANK) + bal(AccountName.MOBILE_WALLET),
        "accounts_payable": bal(AccountName.ACCOUNTS_PAYABLE),
        "debt": bal(AccountName.LOANS),
        "equity": _d(build_balance_sheet(db, business_id)["equity_total"]),
    }
    transactions = _list_transactions(db, business_id)
    return build_monthly_history(transactions, current, today=today)