"""Rule-based accounting engine (R1-R11), first version.

Each transaction is turned into a list of (account, delta) effects, where a positive
delta means the account balance goes up and a negative delta means it goes down.
"""
from calendar import monthrange
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy.orm import Session

from app.tables.account_balance import (
    ASSET_ACCOUNTS,
    EXPENSE_ACCOUNTS,
    LIABILITY_ACCOUNTS,
    AccountBalance,
    AccountName as A,
)
from app.tables.inventory_item import InventoryItem
from app.tables.fixed_asset import FixedAsset
from app.tables.journal_entry import JournalEntry
from app.tables.loan import LoanRecord
from app.tables.month_end_close import MonthEndClose
from app.tables.opening_position import OpeningPosition
from app.tables.party_balance import PartyBalance
from app.tables.transaction import (
    EXPENSE_TRANSACTION_ACCOUNTS,
    PARTIAL_PAYMENT_TYPES,
    PaymentMethod,
    Transaction,
    TransactionType as T,
)
from app.services import inventory
from app.services.request_cache import get_cached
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
    A.PREPAID_EXPENSES: "prepaid_expenses",
    A.ACCOUNTS_RECEIVABLE: "accounts_receivable",
    A.FIXED_ASSETS: "fixed_assets",
    A.ACCUMULATED_DEPRECIATION: "accumulated_depreciation",
    A.OTHER_LONG_TERM_ASSETS: "other_long_term_assets",
    A.LOANS: "outstanding_loans",
    A.SHORT_TERM_BANK_LOANS: "short_term_bank_loans",
    A.SHORT_TERM_BORROWINGS: "short_term_borrowings",
    A.LONG_TERM_LOANS: "long_term_loans",
    A.LEASE_OBLIGATIONS: "lease_obligations",
    A.ACCOUNTS_PAYABLE: "accounts_payable",
    A.CUSTOMER_DEPOSITS: "customer_deposits",
    A.ACCRUED_EXPENSES: "accrued_expenses",
    A.TAXES_PAYABLE: "taxes_payable",
    A.RETAINED_EARNINGS: "retained_earnings",
    A.OWNER_WITHDRAWAL: "owner_drawings",
    A.REVENUE: "revenue",
    A.OTHER_INCOME: "other_income",
    A.COGS: "cost_of_goods_sold",
    A.WAGES_EXPENSE: "wages_expense",
    A.RENT_EXPENSE: "rent_expense",
    A.UTILITIES_EXPENSE: "utilities_expense",
    A.MARKETING_EXPENSE: "marketing_expense",
    A.TRANSPORT_EXPENSE: "transport_expense",
    A.DEPRECIATION_EXPENSE: "depreciation_expense",
    A.OPERATING_EXPENSE: "other_operating_expenses",
    A.INTEREST_EXPENSE: "interest_expense",
    A.INCOME_TAX_EXPENSE: "income_tax_expense",
}


class AccountingEquationError(Exception):
    pass


def resolve_loan_account(lender_type, term_months):
    if term_months is None:
        return A.LOANS
    if lender_type == "bank_mfi" and term_months <= 12:
        return A.SHORT_TERM_BANK_LOANS
    if term_months <= 12:
        return A.SHORT_TERM_BORROWINGS
    return A.LONG_TERM_LOANS


def current_portion_account(loan) -> A:
    """Where the part of a long-term loan due within 12 months is shown."""
    return A.SHORT_TERM_BORROWINGS if getattr(loan, "lender_type", None) == "family_informal" else A.SHORT_TERM_BANK_LOANS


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

    if t in (T.SALE, T.PRODUCT_SALE):  # R1, R2, R3
        fx = [(A.REVENUE, amt), (pay, paid), (A.ACCOUNTS_RECEIVABLE, unpaid)]
        sale_cost = data.cost if t == T.PRODUCT_SALE else None
        if sale_cost:
            fx.extend(((A.COGS, sale_cost), (A.INVENTORY, -sale_cost)))
    elif t == T.CUSTOMER_PAYMENT:  # R4
        fx = [(pay, amt), (A.ACCOUNTS_RECEIVABLE, -amt)]
    elif t == T.CUSTOMER_DEPOSIT:
        fx = [(pay, amt), (A.CUSTOMER_DEPOSITS, amt)]
    elif t == T.DEPOSIT_APPLICATION:
        fx = [(A.CUSTOMER_DEPOSITS, -amt), (A.ACCOUNTS_RECEIVABLE, -amt)]
    elif t == T.SALES_RETURN:
        refund_account = pay or A.ACCOUNTS_RECEIVABLE
        fx = [(A.SALES_RETURNS, amt), (refund_account, -amt)]
        if data.cost:
            fx.extend(((A.INVENTORY, data.cost), (A.COGS, -data.cost)))
    elif t == T.SUPPLIER_RETURN:  # Dr Cash/Bank (or 2000 Accounts payable), Cr 1200 Inventory
        fx = [(A.INVENTORY, -amt), (pay, amt) if pay else (A.ACCOUNTS_PAYABLE, -amt)]
    elif t == T.OPERATING_EXPENSE or t in EXPENSE_TRANSACTION_ACCOUNTS:  # R5
        expense = (
            A(EXPENSE_TRANSACTION_ACCOUNTS[t])
            if t in EXPENSE_TRANSACTION_ACCOUNTS
            else A.OPERATING_EXPENSE
        )
        expense_paid = paid if paid is not None else amt
        expense_unpaid = amt - expense_paid
        fx = [(expense, amt), (pay, -expense_paid), (A.ACCOUNTS_PAYABLE, expense_unpaid)]
    elif t in (T.INVENTORY_PURCHASE, T.STOCK_MATERIALS):  # R6
        fx = [(A.INVENTORY, amt), (pay, -paid), (A.ACCOUNTS_PAYABLE, unpaid)]
    elif t == T.INVENTORY_SOLD:  # R7: cost = quantity sold x average unit cost
        if cogs is None:
            raise ValueError("cogs is required to build the effects of inventory_sold")
        fx = [(A.COGS, cogs), (A.INVENTORY, -cogs)]
    elif t == T.SUPPLIER_PAYMENT:  # R8
        fx = [(A.ACCOUNTS_PAYABLE, -amt), (pay, -amt)]
    elif t in (T.FIXED_ASSET_PURCHASE, T.EQUIPMENT_PURCHASE):  # R9
        fx = [(A.FIXED_ASSETS, amt), (pay, -paid), (A.ACCOUNTS_PAYABLE, unpaid)]
    elif t == T.LOAN_RECEIVED:  # R10
        loan_account = resolve_loan_account(
            getattr(data, "lender_type", None),
            getattr(data, "term_months", None),
        )
        fx = [(pay, amt), (loan_account, amt)]
    elif t == T.LOAN_REPAYMENT:  # R10 principal
        interest = getattr(data, "interest_amount", None) or ZERO
        principal = amt - interest
        loan_account = getattr(data, "loan_account", None) or A.LOANS
        if isinstance(loan_account, str):
            loan_account = A(loan_account)
        # Principal of a long-term loan is paid from its current portion (2400 or 2500) first.
        from_current = getattr(data, "current_portion_amount", None) or ZERO
        current_account = A(getattr(data, "current_portion_account", None) or A.SHORT_TERM_BANK_LOANS)
        fx = [
            (pay, -amt),
            (current_account, -from_current),
            (loan_account, -(principal - from_current)),
            (A.INTEREST_EXPENSE, interest),
        ]
    elif t == T.LOAN_INTEREST_PAYMENT:  # R10 interest
        fx = [(pay, -amt), (A.INTEREST_EXPENSE, amt)]
    elif t in (T.OWNER_CONTRIBUTION, T.OWNER_CAPITAL):  # R11
        fx = [(pay, amt), (A.OWNER_CAPITAL, amt)]
    elif t in (T.OWNER_WITHDRAWAL, T.OWNER_DRAWINGS):  # R11
        fx = [(pay, -amt), (A.OWNER_WITHDRAWAL, amt)]
    elif t == T.OTHER_INCOME:
        fx = [(pay, amt), (A.OTHER_INCOME, amt)]
    elif t == T.INCOME_TAX:
        fx = [(A.INCOME_TAX_EXPENSE, amt), (pay, -amt)]
    elif t == T.TRANSFER:  # R11
        fx = [(pay, -amt), (ACCOUNT_FOR_METHOD[data.to_account], amt)]
    elif t == T.INVENTORY_ADJUSTMENT:
        if data.quantity > 0:
            fx = [(A.INVENTORY, amt), (A.COGS, -amt)]
        else:
            fx = [(A.INVENTORY, -amt), (A.COGS, amt)]
    else:
        raise ValueError(f"Unsupported transaction type: {t}")

    return [(account, delta) for account, delta in fx if delta != 0]


def ensure_balances(db: Session, business_id: UUID) -> dict[str, AccountBalance]:
    """Return the business's balance rows, creating them from the opening position if needed."""
    return get_cached(db, ("balances", business_id), lambda: _load_balances(db, business_id))


def _load_balances(db: Session, business_id: UUID) -> dict[str, AccountBalance]:
    rows = {
        r.account: r
        for r in db.query(AccountBalance).filter(AccountBalance.business_id == business_id).all()
    }
    if rows:
        position = (
            db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).first()
        )
        has_transactions = (
            db.query(Transaction.id).filter(Transaction.business_id == business_id).first()
        )
        initialize_from_opening = position is not None and has_transactions is None and all(
            (row.balance or ZERO) == ZERO for row in rows.values()
        )
        opening_values = _opening_account_values(position) if initialize_from_opening else {}
        for account in A:
            if account.value not in rows:
                row = AccountBalance(
                    business_id=business_id,
                    account=account.value,
                    balance=opening_values.get(account.value, ZERO),
                )
                db.add(row)
                rows[account.value] = row
            elif initialize_from_opening:
                rows[account.value].balance = opening_values[account.value]
        db.flush()
        return rows

    position = (
        db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).first()
    )
    values = _opening_account_values(position)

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
    assets = sum(
        (-balances[a.value] if a == A.ACCUMULATED_DEPRECIATION else balances[a.value])
        for a in ASSET_ACCOUNTS
    )
    liabilities = sum(balances[a.value] for a in LIABILITY_ACCOUNTS)
    expenses = sum(balances[a.value] for a in EXPENSE_ACCOUNTS)
    revenues = (
        balances[A.REVENUE.value]
        + balances[A.OTHER_INCOME.value]
        - balances[A.SALES_RETURNS.value]
    )
    equity = (
        balances[A.OWNER_CAPITAL.value]
        + balances[A.RETAINED_EARNINGS.value]
        - balances[A.OWNER_WITHDRAWAL.value]
        + revenues
        - expenses
    )
    return assets == liabilities + equity


def party_effect(data) -> tuple[str, str, Decimal] | None:
    """Return the customer/supplier subledger change caused by a transaction."""
    transaction_type = data.transaction_type
    amount = data.amount
    paid = resolve_paid(data)

    if transaction_type in (T.SALE, T.PRODUCT_SALE):
        delta = amount - paid
        return ("customer", data.party_name, delta) if delta else None
    if transaction_type == T.CUSTOMER_DEPOSIT:
        return "customer_deposit", data.party_name, amount
    if transaction_type == T.DEPOSIT_APPLICATION:
        return "customer", data.party_name, -amount
    if transaction_type == T.SALES_RETURN and data.payment_method is None:
        return "customer", data.party_name, -amount
    if transaction_type == T.SUPPLIER_RETURN and data.payment_method is None:
        return "supplier", data.party_name, -amount
    if transaction_type == T.CUSTOMER_PAYMENT:
        return "customer", data.party_name, -amount
    if transaction_type in (
        T.OPERATING_EXPENSE,
        *EXPENSE_TRANSACTION_ACCOUNTS.keys(),
        T.INVENTORY_PURCHASE,
        T.STOCK_MATERIALS,
        T.FIXED_ASSET_PURCHASE,
        T.EQUIPMENT_PURCHASE,
    ):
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
    elif data.transaction_type in (T.INVENTORY_PURCHASE, T.STOCK_MATERIALS):
        inventory.receive_stock(db, business_id, data.item_name, data.quantity, data.amount)
    elif data.transaction_type == T.PRODUCT_SALE and data.item_name:
        item = inventory.get_item(db, business_id, data.item_name)
        if item is None or data.cost is None or data.quantity > item.quantity:
            raise ValueError("Product sale stock details were not validated")
        inventory.issue_stock(item, data.quantity, data.cost)
    elif data.transaction_type == T.SALES_RETURN and data.item_name:
        if data.cost is None:
            raise ValueError("Sales return stock cost was not validated")
        inventory.receive_stock(db, business_id, data.item_name, data.quantity, data.cost)
    elif data.transaction_type == T.SUPPLIER_RETURN:
        item = inventory.get_item(db, business_id, data.item_name)
        if item is None or data.quantity > item.quantity or data.amount > item.total_cost:
            raise ValueError("Supplier return exceeds the stock on hand for this item")
        inventory.issue_stock(item, data.quantity, data.amount)
    elif data.transaction_type == T.INVENTORY_ADJUSTMENT:
        item = inventory.get_item(db, business_id, data.item_name)
        if item is None or item.quantity + data.quantity < 0:
            raise ValueError("Inventory adjustment exceeds the available quantity")
        item.quantity += data.quantity
        item.total_cost += data.amount if data.quantity > 0 else -data.amount

    rows = ensure_balances(db, business_id)
    for account, delta in build_effects(data, cogs):
        rows[account.value].balance = rows[account.value].balance + delta

    party_change = party_effect(data)
    if party_change is not None:
        party_ledger.apply_party_delta(db, business_id, *party_change)
    if data.transaction_type == T.DEPOSIT_APPLICATION:
        party_ledger.apply_party_delta(
            db, business_id, "customer_deposit", data.party_name, -data.amount
        )

    if data.transaction_type == T.LOAN_REPAYMENT and getattr(data, "loan_id", None) is not None:
        loan = (
            db.query(LoanRecord)
            .filter(
                LoanRecord.business_id == business_id,
                LoanRecord.id == data.loan_id,
            )
            .first()
        )
        if loan is None:
            raise ValueError("Loan record was not found for this business")
        principal = data.amount - (data.interest_amount or ZERO)
        if principal > loan.outstanding_balance:
            raise ValueError(
                f"Loan principal repayment ({principal}) exceeds the outstanding balance "
                f"({loan.outstanding_balance})."
            )
        loan.outstanding_balance -= principal
        loan.current_portion = (loan.current_portion or ZERO) - (
            getattr(data, "current_portion_amount", None) or ZERO
        )

    if not check_equation({name: row.balance for name, row in rows.items()}):
        raise AccountingEquationError("Assets != Liabilities + Equity after processing")
    return cogs


def _transaction_data(transaction):
    transaction_type = T(transaction.transaction_type)
    return SimpleNamespace(
        transaction_type=transaction_type,
        amount=None if transaction_type == T.INVENTORY_SOLD else transaction.amount,
        amount_paid=transaction.amount_paid,
        payment_method=(
            PaymentMethod(transaction.payment_method)
            if transaction.payment_method
            else None
        ),
        to_account=(
            PaymentMethod(transaction.to_account) if transaction.to_account else None
        ),
        item_name=transaction.item_name,
        quantity=transaction.quantity,
        party_name=transaction.party_name,
        cost=transaction.cost,
        asset_name=transaction.asset_name,
        lender=transaction.lender,
        lender_type=transaction.lender_type,
        term_months=transaction.term_months,
        interest_amount=transaction.interest_amount,
        loan_id=transaction.loan_id,
        loan_account=transaction.loan_account,
        current_portion_amount=transaction.current_portion_amount,
        linked_transaction_id=transaction.linked_transaction_id,
        return_of_transaction_id=transaction.return_of_transaction_id,
    )


def _opening_account_values(position) -> dict[str, Decimal]:
    values = {account.value: ZERO for account in A}
    if position is not None:
        for account, field in OPENING_FIELD_MAP.items():
            values[account.value] = Decimal(str(getattr(position, field, 0) or 0))
        values[A.OWNER_CAPITAL.value] = (
            Decimal(str(position.owners_equity))
            if position.owners_equity is not None
            else sum(
                -values[account.value] if account == A.ACCUMULATED_DEPRECIATION else values[account.value]
                for account in ASSET_ACCOUNTS
            )
            - sum(values[account.value] for account in LIABILITY_ACCOUNTS)
            - values[A.RETAINED_EARNINGS.value]
        )
        # Stock on hand at the start is counted as cost of goods on the first day, the same way
        # goods bought for resale are counted when bought, so it is never left on the books unused.
        values[A.COGS.value] += values[A.INVENTORY.value]
        values[A.INVENTORY.value] = ZERO
    return values


def rebuild_derived_state(db: Session, business_id: UUID, all_transactions, remaining_transactions) -> None:
    """Rebuild balances, parties, and weighted-average stock after a deletion."""
    from app.services.journal import DEBIT_NORMAL_ACCOUNTS

    items = db.query(InventoryItem).filter(InventoryItem.business_id == business_id).all()
    inventory_state = {
        item.item_key: [Decimal(str(item.quantity)), Decimal(str(item.total_cost)), item.item_name]
        for item in items
    }
    closes = (
        db.query(MonthEndClose)
        .filter(MonthEndClose.business_id == business_id)
        .order_by(MonthEndClose.period.asc())
        .all()
    )

    def close_date(close):
        return date(
            close.period.year,
            close.period.month,
            monthrange(close.period.year, close.period.month)[1],
        )

    events = [
        (transaction.transaction_date, 0, transaction.id, "transaction", transaction)
        for transaction in all_transactions
    ] + [
        (close_date(close), 1, close.id, "close", close)
        for close in closes
    ]

    def reverse_inventory_transaction(transaction):
        data = _transaction_data(transaction)
        item_name = data.item_name
        if data.transaction_type not in {
            T.INVENTORY_PURCHASE,
            T.STOCK_MATERIALS,
            T.INVENTORY_SOLD,
            T.PRODUCT_SALE,
            T.SALES_RETURN,
            T.SUPPLIER_RETURN,
            T.INVENTORY_ADJUSTMENT,
        } or not item_name:  # product sales and returns without a tracked item move no stock
            return
        state = inventory_state.get(inventory.item_key(item_name))
        if state is None:
            raise ValueError("The inventory item for a transaction no longer exists")
        if data.transaction_type in (T.INVENTORY_PURCHASE, T.STOCK_MATERIALS):
            state[0] -= data.quantity
            state[1] -= data.amount
        elif data.transaction_type == T.INVENTORY_SOLD:
            state[0] += data.quantity
            state[1] += transaction.amount
        elif data.transaction_type == T.PRODUCT_SALE:
            state[0] += data.quantity
            state[1] += data.cost
        elif data.transaction_type == T.SALES_RETURN:
            state[0] -= data.quantity
            state[1] -= data.cost
        elif data.transaction_type == T.SUPPLIER_RETURN:
            state[0] += data.quantity
            state[1] += data.amount
        else:
            state[0] -= data.quantity
            state[1] -= transaction.amount if data.quantity > 0 else -transaction.amount

    for _, _, _, event_type, record in reversed(sorted(events)):
        if event_type == "transaction":
            reverse_inventory_transaction(record)
            continue
        for adjustment in (record.details or {}).get("stock_adjustments", []):
            state = inventory_state.get(inventory.item_key(adjustment["item_name"]))
            if state is None:
                raise ValueError("The inventory item for a month-end count no longer exists")
            state[0] -= Decimal(adjustment["quantity_delta"])
            state[1] -= Decimal(adjustment["value_delta"])

    if any(quantity < 0 or cost < 0 for quantity, cost, _ in inventory_state.values()):
        raise ValueError("Inventory history cannot be rebuilt safely")

    for item in items:
        quantity, cost, _ = inventory_state[item.item_key]
        item.quantity = quantity
        item.total_cost = cost

    rows = ensure_balances(db, business_id)
    position = db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).first()
    opening_values = _opening_account_values(position)
    for account in A:
        rows[account.value].balance = opening_values[account.value]

    for party in db.query(PartyBalance).filter(PartyBalance.business_id == business_id).all():
        party.balance = party.opening_balance

    active_ids = {transaction.id for transaction in remaining_transactions}
    for asset in db.query(FixedAsset).filter(FixedAsset.business_id == business_id).all():
        asset.active = asset.origin_transaction_id in active_ids
    for loan in db.query(LoanRecord).filter(LoanRecord.business_id == business_id).all():
        loan.outstanding_balance = (
            loan.principal
            if loan.origin_transaction_id is None or loan.origin_transaction_id in active_ids
            else ZERO
        )
        loan.current_portion = ZERO

    active_events = [
        (transaction.transaction_date, 0, transaction.id, "transaction", transaction)
        for transaction in remaining_transactions
    ] + [
        (close_date(close), 1, close.id, "close", close)
        for close in closes
    ]
    loans_by_id = {loan.id: loan for loan in db.query(LoanRecord).filter(LoanRecord.business_id == business_id).all()}
    for _, _, _, event_type, record in sorted(active_events):
        if event_type == "transaction":
            data = _transaction_data(record)
            if data.transaction_type == T.LOAN_REPAYMENT and data.loan_id in loans_by_id:
                data.current_portion_account = current_portion_account(loans_by_id[data.loan_id]).value
            apply_transaction(db, business_id, data)
            continue
        close_journal_ids = [
            journal_id
            for journal_id in (
                record.journal_entry_id,
                (record.details or {}).get("accrual_reversal_journal_entry_id"),
            )
            if journal_id is not None
        ]
        for journal_id in close_journal_ids:
            journal = db.query(JournalEntry).filter(JournalEntry.id == journal_id).one()
            for line in journal.lines:
                account = A(line.account_name)
                debit = Decimal(line.debit)
                credit = Decimal(line.credit)
                delta = debit - credit if account in DEBIT_NORMAL_ACCOUNTS else credit - debit
                rows[account.value].balance += delta
        for adjustment in (record.details or {}).get("stock_adjustments", []):
            item = (
                db.query(InventoryItem)
                .filter(
                    InventoryItem.business_id == business_id,
                    InventoryItem.item_key == inventory.item_key(adjustment["item_name"]),
                )
                .one()
            )
            item.quantity = Decimal(adjustment["actual_quantity"])
            item.total_cost += Decimal(adjustment["value_delta"])
        for loan_data in (record.details or {}).get("loan_reclassifications", []):
            loan = (
                db.query(LoanRecord)
                .filter(
                    LoanRecord.business_id == business_id,
                    LoanRecord.id == loan_data["loan_id"],
                )
                .one()
            )
            if "current_portion_change" in loan_data:
                loan.current_portion += Decimal(loan_data["current_portion_change"])
            else:  # closes posted before current-portion tracking moved the whole loan
                loan.account_name = loan_data["to_account"]
        if not check_equation({name: row.balance for name, row in rows.items()}):
            raise AccountingEquationError(
                f"Rebuilding month-end close {record.period} would unbalance the accounting equation"
            )
