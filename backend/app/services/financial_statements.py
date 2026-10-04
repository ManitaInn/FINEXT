from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.account_balance import (
    ASSET_ACCOUNTS,
    LIABILITY_ACCOUNTS,
    AccountName,
)
from app.models.transaction import Transaction
from app.services.accounting import ensure_balances

ZERO = Decimal("0")


def _as_decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _fetch_account_balance(balances: dict[str, object], account_name: str) -> Decimal:
    row = balances.get(account_name)
    if row is None:
        return ZERO
    return _as_decimal(getattr(row, "balance", ZERO))


def _list_transactions(db: Session, business_id, start_date=None, end_date=None):
    query = db.query(Transaction).filter(Transaction.business_id == business_id)
    if start_date is not None:
        query = query.filter(Transaction.transaction_date >= start_date)
    if end_date is not None:
        query = query.filter(Transaction.transaction_date <= end_date)
    return query.order_by(Transaction.transaction_date.asc(), Transaction.id.asc()).all()


def build_income_statement(db: Session, business_id) -> dict[str, Decimal]:
    balances = ensure_balances(db, business_id)
    revenue = _fetch_account_balance(balances, AccountName.REVENUE.value)
    cogs = _fetch_account_balance(balances, AccountName.COGS.value)
    operating_expenses = _fetch_account_balance(balances, AccountName.OPERATING_EXPENSE.value)
    interest_expense = _fetch_account_balance(balances, AccountName.INTEREST_EXPENSE.value)

    gross_profit = revenue - cogs
    net_income = gross_profit - operating_expenses - interest_expense

    return {
        "revenue": revenue,
        "cost_of_goods_sold": cogs,
        "gross_profit": gross_profit,
        "operating_expenses": operating_expenses,
        "interest_expense": interest_expense,
        "net_income": net_income,
    }


def build_balance_sheet(db: Session, business_id) -> dict[str, Decimal | bool]:
    balances = ensure_balances(db, business_id)

    assets_total = sum(
        _fetch_account_balance(balances, account.value) for account in ASSET_ACCOUNTS
    )
    liabilities_total = sum(
        _fetch_account_balance(balances, account.value) for account in LIABILITY_ACCOUNTS
    )
    equity_total = _fetch_account_balance(balances, AccountName.OWNER_CAPITAL.value)
    equity_total -= _fetch_account_balance(balances, AccountName.OWNER_WITHDRAWAL.value)
    equity_total += _fetch_account_balance(balances, AccountName.REVENUE.value)
    equity_total -= _fetch_account_balance(balances, AccountName.COGS.value)
    equity_total -= _fetch_account_balance(balances, AccountName.OPERATING_EXPENSE.value)
    equity_total -= _fetch_account_balance(balances, AccountName.INTEREST_EXPENSE.value)

    balance_check = assets_total == liabilities_total + equity_total
    return {
        "assets_total": assets_total,
        "liabilities_total": liabilities_total,
        "equity_total": equity_total,
        "balance_check": balance_check,
    }


def build_cash_flow_statement(db: Session, business_id, start_date=None, end_date=None) -> dict[str, dict[str, Decimal] | Decimal]:
    transactions = _list_transactions(db, business_id, start_date, end_date)

    operating_inflows = ZERO
    operating_outflows = ZERO
    investing_inflows = ZERO
    investing_outflows = ZERO
    financing_inflows = ZERO
    financing_outflows = ZERO

    for txn in transactions:
        cash_amount = _as_decimal(getattr(txn, "amount_paid", None))
        if cash_amount == ZERO:
            continue

        type_name = getattr(txn, "transaction_type", None)
        if type_name in {"sale", "customer_payment"}:
            operating_inflows += cash_amount
        elif type_name in {"operating_expense", "inventory_purchase", "supplier_payment", "loan_interest_payment"}:
            operating_outflows += cash_amount
        elif type_name in {"fixed_asset_purchase"}:
            investing_outflows += cash_amount
        elif type_name in {"loan_received"}:
            financing_inflows += cash_amount
        elif type_name in {"owner_withdrawal", "loan_repayment"}:
            financing_outflows += cash_amount

    operating_activities = {
        "inflows": operating_inflows,
        "outflows": operating_outflows,
        "net": operating_inflows - operating_outflows,
    }
    investing_activities = {
        "inflows": investing_inflows,
        "outflows": investing_outflows,
        "net": investing_inflows - investing_outflows,
    }
    financing_activities = {
        "inflows": financing_inflows,
        "outflows": financing_outflows,
        "net": financing_inflows - financing_outflows,
    }

    net_cash_change = (
        operating_activities["net"]
        + investing_activities["net"]
        + financing_activities["net"]
    )

    return {
        "operating_activities": operating_activities,
        "investing_activities": investing_activities,
        "financing_activities": financing_activities,
        "net_cash_change": net_cash_change,
    }
