"""AI financial manager triggers that are not plain ratio thresholds.

Implements the AI Triggers sheet rows that the ratio framework cannot cover:
  #2  Sales spike                  #9  Cash running short
  #7  Slow-paying customers (aging) #10 Profit not turning into cash
  #8  Overdue supplier bills        #14 New loan while weak
Ratio-based triggers (#1, #3-#6, #11-#13) come from the ratio framework signals.

No payment terms are captured on credit sales or bills, so an open item is
treated as due on its transaction date and "days past terms" is its age.
"""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from app.tables.account_balance import AccountName as A
from app.tables.journal_entry import JournalEntry, JournalLine
from app.tables.opening_position import OpeningPosition
from app.tables.party_balance import PartyBalance
from app.tables.transaction import Transaction
from app.services.journal import DEBIT_NORMAL_ACCOUNTS
from app.services.party_ledger import party_key

ZERO = Decimal("0")
CENT = Decimal("0.01")
CASH_ACCOUNTS = (A.CASH, A.BANK, A.MOBILE_WALLET)
# "Usual expenses" for cash runway: cash operating costs, interest and tax.
CASH_EXPENSE_ACCOUNTS = (
    A.OPERATING_EXPENSE,
    A.RENT_EXPENSE,
    A.WAGES_EXPENSE,
    A.UTILITIES_EXPENSE,
    A.INTERNET_PHONE_EXPENSE,
    A.TRANSPORT_EXPENSE,
    A.MARKETING_EXPENSE,
    A.REPAIRS_EXPENSE,
    A.INSURANCE_EXPENSE,
    A.BANK_FEES_EXPENSE,
    A.LICENCES_EXPENSE,
    A.OTHER_EXPENSE,
    A.INTEREST_EXPENSE,
    A.INCOME_TAX_EXPENSE,
)
PROFIT_ACCOUNTS_POSITIVE = (A.REVENUE, A.OTHER_INCOME)
CUSTOMER_CREDIT_TYPES = {"sale", "product_sale"}
SUPPLIER_CREDIT_TYPES = {
    "operating_expense", "rent", "wages", "utilities", "transport", "marketing", "repairs",
    "fees_licences", "other_cost", "goods_for_resale", "inventory_purchase", "stock_materials",
    "fixed_asset_purchase", "equipment_purchase",
}
DSCR_YELLOW = Decimal("1.25")


def _key(value: date) -> int:
    return value.year * 12 + value.month - 1


def _signal(trigger, category, severity, metric, value, threshold, pattern, indicator, explanation, action):
    return {
        "trigger": trigger,
        "category": category,
        "severity": severity,
        "metric": metric,
        "value": value,
        "threshold": threshold,
        "detected_pattern": pattern,
        "supporting_indicator": indicator,
        "explanation": explanation,
        "suggested_action": action,
    }


class _Ledger:
    """Monthly account movements and month-end cash from posted journal lines."""

    def __init__(self, db, business_id):
        rows = (
            db.query(JournalEntry.entry_date, JournalLine.account_name, JournalLine.debit, JournalLine.credit)
            .join(JournalLine, JournalLine.journal_entry_id == JournalEntry.id)
            .filter(JournalEntry.business_id == business_id)
            .order_by(JournalEntry.entry_date, JournalEntry.id)
            .all()
        )
        self.movement: dict[int, dict[A, Decimal]] = {}
        self.cash_change: dict[int, Decimal] = {}
        self.cash = ZERO
        self.first_key = None
        for entry_date, account_name, debit, credit in rows:
            account = A(account_name)
            debit, credit = Decimal(str(debit or 0)), Decimal(str(credit or 0))
            change = debit - credit if account in DEBIT_NORMAL_ACCOUNTS else credit - debit
            key = _key(entry_date)
            self.first_key = key if self.first_key is None else min(self.first_key, key)
            month = self.movement.setdefault(key, {})
            month[account] = month.get(account, ZERO) + change
            if account in CASH_ACCOUNTS:
                self.cash += change
                self.cash_change[key] = self.cash_change.get(key, ZERO) + change

    def amount(self, key: int, accounts) -> Decimal:
        month = self.movement.get(key, {})
        return sum((month.get(account, ZERO) for account in accounts), ZERO)

    def revenue(self, key: int) -> Decimal:
        return self.amount(key, (A.REVENUE,)) - self.amount(key, (A.SALES_RETURNS,))

    def net_profit(self, key: int) -> Decimal:
        month = self.movement.get(key, {})
        income = sum((month.get(account, ZERO) for account in PROFIT_ACCOUNTS_POSITIVE), ZERO)
        income -= month.get(A.SALES_RETURNS, ZERO)
        costs = sum(
            (change for account, change in month.items() if account.value.endswith("expense") or account == A.COGS),
            ZERO,
        )
        return income - costs

    def usual_monthly_expenses(self, current_key: int) -> Decimal | None:
        months = [key for key in range(current_key - 3, current_key) if self.first_key is not None and key >= self.first_key]
        if not months:
            return None
        average = sum((self.amount(key, CASH_EXPENSE_ACCOUNTS) for key in months), ZERO) / len(months)
        return average if average > ZERO else None


def _sales_spike(ledger: _Ledger, today_key: int) -> list[dict]:
    prior = [today_key - offset for offset in (1, 2, 3)]
    if ledger.first_key is None or min(prior) < ledger.first_key:
        return []
    average = sum((ledger.revenue(key) for key in prior), ZERO) / 3
    current = ledger.revenue(today_key)
    if average <= ZERO or current < average * Decimal("1.5"):
        return []
    severity = "high" if current >= average * 2 else "medium"
    ratio = ((current / average - 1) * 100).quantize(CENT, rounding=ROUND_HALF_UP)
    return [
        _signal(
            2, "Record check", severity, "revenue_vs_3_month_average", ratio,
            Decimal("100.00") if severity == "high" else Decimal("50.00"),
            f"Sales this month are {ratio}% above the 3-month average",
            "Month-to-date revenue vs average of the last 3 months",
            "Look for duplicate entries, one large one-off order, or a deposit entered as a sale.",
            "Confirm the large entries and that none is duplicated.",
        )
    ]


def _open_items(db, business_id, party_type: str, credit_types: set[str], opening_date: date | None):
    """Oldest unpaid date per party, allocating payments to the oldest items first."""
    transactions = (
        db.query(Transaction)
        .filter(Transaction.business_id == business_id)
        .all()
    )
    reversed_ids = {row.reversal_of_id for row in transactions if row.reversal_of_id is not None}
    items: dict[str, list[tuple[date, Decimal]]] = {}
    for row in transactions:
        if row.transaction_type not in credit_types or not row.party_name:
            continue
        if row.reversal_of_id is not None or row.id in reversed_ids:
            continue
        paid = row.amount if row.amount_paid is None else row.amount_paid
        unpaid = Decimal(str(row.amount)) - Decimal(str(paid))
        if unpaid > ZERO:
            items.setdefault(party_key(row.party_name), []).append((row.transaction_date, unpaid))

    oldest: dict[str, tuple[str, date, Decimal]] = {}
    parties = (
        db.query(PartyBalance)
        .filter(PartyBalance.business_id == business_id, PartyBalance.party_type == party_type)
        .all()
    )
    for party in parties:
        outstanding = Decimal(str(party.balance or 0))
        if outstanding <= ZERO:
            continue
        party_items = sorted(items.get(party.party_key, []), reverse=True)  # newest first
        if party.opening_balance and opening_date is not None:
            party_items.append((opening_date, Decimal(str(party.opening_balance))))
        remaining = outstanding
        oldest_date = None
        for item_date, unpaid in party_items:
            if remaining <= ZERO:
                break
            oldest_date = item_date
            remaining -= unpaid
        if oldest_date is not None:
            oldest[party.party_key] = (party.party_name, oldest_date, outstanding)
    return oldest


def _aging(db, business_id, today: date, opening_date, *, customers: bool) -> list[dict]:
    if customers:
        open_items = _open_items(db, business_id, "customer", CUSTOMER_CREDIT_TYPES, opening_date)
        yellow, red = 30, 60
    else:
        open_items = _open_items(db, business_id, "supplier", SUPPLIER_CREDIT_TYPES, opening_date)
        yellow, red = 45, 60
    overdue = [
        (name, (today - oldest_date).days, balance)
        for name, oldest_date, balance in open_items.values()
        if (today - oldest_date).days >= yellow
    ]
    if not overdue:
        return []
    overdue.sort(key=lambda item: (-item[1], -item[2]))
    name, days, balance = overdue[0]
    severity = "high" if days >= red else "medium"
    count = len(overdue)
    if customers:
        return [
            _signal(
                7, "Working-capital risk", severity, "customer_days_overdue", days,
                red if severity == "high" else yellow,
                f"{count} customer balance(s) unpaid for {yellow}+ days; oldest is {name} at {days} days",
                "Customer open items, oldest unpaid sale",
                "Weak follow-up, a struggling customer, or credit terms that are too generous.",
                "Remind the largest overdue accounts first, ask a deposit, shorten terms, pause credit.",
            )
        ]
    return [
        _signal(
            8, "Working-capital risk", severity, "supplier_days_unpaid", days,
            red if severity == "high" else yellow,
            f"{count} supplier bill(s) unpaid for {yellow}+ days; oldest is {name} at {days} days",
            "Supplier open items, oldest unpaid bill",
            "A cash shortage, a dispute, or a payment that was not recorded.",
            "Pay the oldest and smallest first.",
        )
    ]


def _runway_months(cash: Decimal, usual: Decimal | None) -> Decimal | None:
    if usual is None:
        return None
    return (cash / usual).quantize(CENT, rounding=ROUND_HALF_UP)


def _cash_running_short(ledger: _Ledger, today_key: int) -> list[dict]:
    runway = _runway_months(ledger.cash, ledger.usual_monthly_expenses(today_key))
    if runway is None or runway >= 1:
        return []
    severity = "high" if runway < Decimal("0.5") else "medium"
    return [
        _signal(
            9, "Liquidity risk", severity, "cash_runway_months", runway,
            Decimal("0.50") if severity == "high" else Decimal("1.00"),
            f"Cash on hand covers {runway} month(s) of usual expenses",
            "Cash and bank vs average monthly expenses of the last 3 months",
            "Costs above receipts, a large stock or equipment purchase, or drawings.",
            "Delay non-urgent purchases and drawings, chase receivables, list payments due in the next 14 days.",
        )
    ]


def _profit_not_cash(ledger: _Ledger, today_key: int) -> list[dict]:
    streak = 0
    key = today_key - 1
    while ledger.first_key is not None and key > ledger.first_key:
        if ledger.net_profit(key) > ZERO and ledger.cash_change.get(key, ZERO) < ZERO:
            streak += 1
            key -= 1
            continue
        break
    if streak < 2:
        return []
    severity = "high" if streak >= 3 else "medium"
    return [
        _signal(
            10, "Cash-flow risk", severity, "profitable_months_with_falling_cash", streak,
            3 if severity == "high" else 2,
            f"Profit was positive but cash and bank fell {streak} months in a row",
            "Monthly net profit vs change in cash and bank",
            "Stock build-up, unpaid customers, loan repayments, drawings or equipment purchases.",
            "Show where the cash went (stock, customers, loans, owner) and act on the largest.",
        )
    ]


def _new_loan_while_weak(db, business_id, ledger: _Ledger, today: date, ratio_framework) -> list[dict]:
    window_start = today - timedelta(days=30)
    transactions = (
        db.query(Transaction)
        .filter(Transaction.business_id == business_id, Transaction.transaction_date >= window_start)
        .all()
    )
    reversed_ids = {row.reversal_of_id for row in transactions if row.reversal_of_id is not None}
    new_loans = [
        row for row in transactions
        if row.transaction_type == "loan_received" and row.reversal_of_id is None and row.id not in reversed_ids
    ]
    if not new_loans:
        return []
    borrowed = sum((Decimal(str(row.amount)) for row in new_loans), ZERO)
    dscr = next(
        (row["value"] for row in (ratio_framework or {}).get("ratios", []) if row["key"] == "dscr"),
        None,
    )
    runway_before = _runway_months(ledger.cash - borrowed, ledger.usual_monthly_expenses(_key(today)))
    reasons = []
    if dscr is not None and dscr < DSCR_YELLOW:
        reasons.append(f"DSCR is {dscr}x, below its yellow line of {DSCR_YELLOW}x")
    if runway_before is not None and runway_before < Decimal("0.5"):
        reasons.append(f"cash before the loan covered only {runway_before} month(s) of expenses")
    if not reasons:
        return []
    return [
        _signal(
            14, "Debt risk", "high", "new_loan_while_weak", borrowed, None,
            "A loan was received while " + " and ".join(reasons),
            "Loans received in the last 30 days",
            "Borrowing to repay borrowing.",
            "Show what the new instalment does to coverage and cash before the owner commits.",
        )
    ]


def build_trigger_signals(db, business_id, ratio_framework=None, today: date | None = None) -> list[dict]:
    today = today or date.today()
    today_key = _key(today)
    ledger = _Ledger(db, business_id)
    position = db.query(OpeningPosition).filter(OpeningPosition.business_id == business_id).first()
    opening_date = position.as_of_date if position is not None else None
    if opening_date is None and ledger.first_key is not None:
        opening_date = date(ledger.first_key // 12, ledger.first_key % 12 + 1, 1)
    return [
        *_sales_spike(ledger, today_key),
        *_aging(db, business_id, today, opening_date, customers=True),
        *_aging(db, business_id, today, opening_date, customers=False),
        *_cash_running_short(ledger, today_key),
        *_profit_not_cash(ledger, today_key),
        *_new_loan_while_weak(db, business_id, ledger, today, ratio_framework),
    ]
