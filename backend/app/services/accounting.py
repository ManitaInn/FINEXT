"""Rule-based accounting engine (R1-R11), first version.

Each transaction is turned into a list of (account, delta) effects, where a positive
delta means the account balance goes up and a negative delta means it goes down.
"""
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.account_balance import (
    ASSET_ACCOUNTS,
    EXPENSE_ACCOUNTS,
    LIABILITY_ACCOUNTS,
    AccountBalance,
    AccountName as A,
)
from app.models.opening_position import OpeningPosition
from app.models.transaction import PARTIAL_PAYMENT_TYPES, PaymentMethod, TransactionType as T
from app.services import inventory
from app.services import party_ledger

ZERO = Decimal("0")

ACCOUNT_FOR_METHOD = {
    PaymentMethod.CASH: A.CASH,
    PaymentMethod.BANK: A.BANK,
    PaymentMethod.MOBILE_WALLET: A.MOBILE_WALLET,
}

OPENING_FIELD_MAP = {
    A.CASH: "cash",
    A.BANK: "bank_balance",
    A.MOBILE_WALLET: "mobile_wallet_balance",
    A.INVENTORY: "inventory",
    A.ACCOUNTS_RECEIVABLE: "accounts_receivable",
    A.FIXED_ASSETS: "fixed_assets",
    A.LOANS: "outstanding_loans",
    A.ACCOUNTS_PAYABLE: "accounts_payable",
}


class AccountingEquationError(Exception):
    pass


def resolve_paid(data):
    """Amount paid now for partial-payment types (defaults to fully paid); None otherwise."""
    if data.transaction_type in PARTIAL_PAYMENT_TYPES:
        return data.amount if data.amount_paid is None else data.amount_paid
    return None


def build_effects(data, cogs: Decimal | None = None) -> list[tuple[A, Decimal]]:
    """Map a validated TransactionCreate to accounting effects (rules R1-R11).

    `cogs` is the calculated cost of goods sold, needed only for inventory_sold (R7).
    """
    t = data.transaction_type
    amt = data.amount
    pay = ACCOUNT_FOR_METHOD.get(data.payment_method)
    paid = resolve_paid(data)
    unpaid = (amt - paid) if paid is not None else ZERO

    if t == T.SALE:  # R1, R2, R3
        fx = [(A.REVENUE, amt), (pay, paid), (A.ACCOUNTS_RECEIVABLE, unpaid)]
    elif t == T.CUSTOMER_PAYMENT:  # R4
        fx = [(pay, amt), (A.ACCOUNTS_RECEIVABLE, -amt)]
    elif t == T.OPERATING_EXPENSE:  # R5
        fx = [(A.OPERATING_EXPENSE, amt), (pay, -paid), (A.ACCOUNTS_PAYABLE, unpaid)]
    elif t == T.INVENTORY_PURCHASE:  # R6
        fx = [(A.INVENTORY, amt), (pay, -paid), (A.ACCOUNTS_PAYABLE, unpaid)]
    elif t == T.INVENTORY_SOLD:  # R7: cost = quantity sold x average unit cost
        if cogs is None:
            raise ValueError("cogs is required to build the effects of inventory_sold")
        fx = [(A.COGS, cogs), (A.INVENTORY, -cogs)]
    elif t == T.SUPPLIER_PAYMENT:  # R8
        fx = [(A.ACCOUNTS_PAYABLE, -amt), (pay, -amt)]
    elif t == T.FIXED_ASSET_PURCHASE:  # R9
        fx = [(A.FIXED_ASSETS, amt), (pay, -paid), (A.ACCOUNTS_PAYABLE, unpaid)]
    elif t == T.LOAN_RECEIVED:  # R10
        fx = [(pay, amt), (A.LOANS, amt)]
    elif t == T.LOAN_REPAYMENT:  # R10 principal
        fx = [(pay, -amt), (A.LOANS, -amt)]
    elif t == T.LOAN_INTEREST_PAYMENT:  # R10 interest
        fx = [(pay, -amt), (A.INTEREST_EXPENSE, amt)]
    elif t == T.OWNER_CONTRIBUTION:  # R11
        fx = [(pay, amt), (A.OWNER_CAPITAL, amt)]
    elif t == T.OWNER_WITHDRAWAL:  # R11
        fx = [(pay, -amt), (A.OWNER_WITHDRAWAL, amt)]
    elif t == T.TRANSFER:  # R11
        fx = [(pay, -amt), (ACCOUNT_FOR_METHOD[data.to_account], amt)]
    else:
        raise ValueError(f"Unsupported transaction type: {t}")

    return [(account, delta) for account, delta in fx if delta != 0]


def ensure_balances(db: Session, business_id: UUID) -> dict[str, AccountBalance]:
    """Return the business's balance rows, creating them from the opening position if needed."""
    rows = {
        r.account: r
        for r in db.query(AccountBalance).filter(AccountBalance.business_id == business_id).all()
    }
    if rows:
        return rows

    values = {a.value: ZERO for a in A}
    position = (
        db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).first()
    )
    if position is not None:
        for account, field in OPENING_FIELD_MAP.items():
            values[account.value] = Decimal(str(getattr(position, field, 0) or 0))

    # Opening owner's capital is derived so the accounting equation holds from day one.
    assets = sum(values[a.value] for a in ASSET_ACCOUNTS)
    liabilities = sum(values[a.value] for a in LIABILITY_ACCOUNTS)
    values[A.OWNER_CAPITAL.value] = (
        Decimal(str(getattr(position, "owners_equity", None)))
        if position is not None and getattr(position, "owners_equity", None) is not None
        else assets - liabilities
    )

    for name, balance in values.items():
        row = AccountBalance(business_id=business_id, account=name, balance=balance)
        db.add(row)
        rows[name] = row
    db.flush()
    return rows


def get_balances(db: Session, business_id: UUID) -> dict[str, Decimal]:
    return {name: row.balance for name, row in ensure_balances(db, business_id).items()}


def check_equation(balances: dict[str, Decimal]) -> bool:
    """Assets = Liabilities + Equity (capital - withdrawals + revenue - expenses)."""
    assets = sum(balances[a.value] for a in ASSET_ACCOUNTS)
    liabilities = sum(balances[a.value] for a in LIABILITY_ACCOUNTS)
    expenses = sum(balances[a.value] for a in EXPENSE_ACCOUNTS)
    equity = (
        balances[A.OWNER_CAPITAL.value]
        - balances[A.OWNER_WITHDRAWAL.value]
        + balances[A.REVENUE.value]
        - expenses
    )
    return assets == liabilities + equity


def party_effect(data) -> tuple[str, str, Decimal] | None:
    """Return the customer/supplier subledger change caused by a transaction."""
    transaction_type = data.transaction_type
    amount = data.amount
    paid = resolve_paid(data)

    if transaction_type == T.SALE:
        delta = amount - paid
        return ("customer", data.party_name, delta) if delta else None
    if transaction_type == T.CUSTOMER_PAYMENT:
        return "customer", data.party_name, -amount
    if transaction_type in (T.OPERATING_EXPENSE, T.INVENTORY_PURCHASE, T.FIXED_ASSET_PURCHASE):
        delta = amount - paid
        return ("supplier", data.party_name, delta) if delta else None
    if transaction_type == T.SUPPLIER_PAYMENT:
        return "supplier", data.party_name, -amount
    return None


def apply_transaction(db: Session, business_id, data) -> Decimal | None:
    """Update stock and account balances for a validated transaction, then verify the equation.

    Returns the calculated cost of goods sold for inventory_sold, otherwise None.
    """
    cogs = None
    if data.transaction_type == T.INVENTORY_SOLD:
        item = inventory.get_item(db, business_id, data.item_name)
        cogs = inventory.compute_cogs(item, data.quantity)
        inventory.issue_stock(item, data.quantity, cogs)
    elif data.transaction_type == T.INVENTORY_PURCHASE:
        inventory.receive_stock(db, business_id, data.item_name, data.quantity, data.amount)

    rows = ensure_balances(db, business_id)
    for account, delta in build_effects(data, cogs):
        rows[account.value].balance = rows[account.value].balance + delta

    party_change = party_effect(data)
    if party_change is not None:
        party_ledger.apply_party_delta(db, business_id, *party_change)

    if not check_equation({name: row.balance for name, row in rows.items()}):
        raise AccountingEquationError("Assets != Liabilities + Equity after processing")
    return cogs