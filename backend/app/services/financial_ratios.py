from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from app.services.health_areas import BORROWING, MONEY_TIED_UP, PAYING_BILLS, PROFIT
from app.tables.account_balance import AccountName
from app.tables.journal_entry import JournalEntry, JournalLine
from app.tables.loan import LoanRecord
from app.tables.opening_position import OpeningPosition
from app.tables.transaction import Transaction
from app.services import loan_schedule
from app.services.request_cache import get_cached
from app.services.journal import DEBIT_NORMAL_ACCOUNTS

ZERO = Decimal("0")
ONE_HUNDRED = Decimal("100")
CENT = Decimal("0.01")
DEBT_ACCOUNTS = {
    AccountName.LOANS,
    AccountName.SHORT_TERM_BANK_LOANS,
    AccountName.SHORT_TERM_BORROWINGS,
    AccountName.LONG_TERM_LOANS,
    AccountName.LEASE_OBLIGATIONS,
}
OPERATING_EXPENSE_ACCOUNTS = {
    AccountName.OPERATING_EXPENSE,
    AccountName.RENT_EXPENSE,
    AccountName.WAGES_EXPENSE,
    AccountName.UTILITIES_EXPENSE,
    AccountName.INTERNET_PHONE_EXPENSE,
    AccountName.TRANSPORT_EXPENSE,
    AccountName.MARKETING_EXPENSE,
    AccountName.REPAIRS_EXPENSE,
    AccountName.INSURANCE_EXPENSE,
    AccountName.DEPRECIATION_EXPENSE,
    AccountName.BANK_FEES_EXPENSE,
    AccountName.LICENCES_EXPENSE,
    AccountName.OTHER_EXPENSE,
}
CURRENT_ASSET_ACCOUNTS = {
    AccountName.CASH,
    AccountName.BANK,
    AccountName.MOBILE_WALLET,
    AccountName.ACCOUNTS_RECEIVABLE,
    AccountName.INVENTORY,
    AccountName.PREPAID_EXPENSES,
}
CURRENT_LIABILITY_ACCOUNTS = {
    AccountName.ACCOUNTS_PAYABLE,
    AccountName.CUSTOMER_DEPOSITS,
    AccountName.ACCRUED_EXPENSES,
    AccountName.TAXES_PAYABLE,
    AccountName.SHORT_TERM_BANK_LOANS,
    AccountName.SHORT_TERM_BORROWINGS,
}

# The checks shown and scored on Financial Health. Other ratios (EBITDA margin, receivable
# days, monthly revenue growth, interest coverage, debt-to-asset) are still calculated for
# statements and debt capacity, but are not scored: they repeat what these checks measure.
RATIO_DEFINITIONS = (
    {
        "key": "current_ratio",
        "label": "Current ratio",
        "unit": "x",
        "frequency": "Monthly",
        "minimum_months": 0,
        "benchmark": Decimal("1.50"),
        "yellow": Decimal("1.20"),
        "red": Decimal("1.00"),
        "direction": "higher",
    },
    {
        "key": "gross_profit_margin",
        "label": "Gross profit margin",
        "unit": "%",
        "frequency": "Monthly",
        "minimum_months": 1,
        "benchmark": Decimal("33.0"),
        "yellow": Decimal("28.0"),
        "red": Decimal("23.0"),
        "direction": "higher",
    },
    {
        "key": "net_profit_margin",
        "label": "Net profit margin",
        "unit": "%",
        "frequency": "Monthly",
        "minimum_months": 1,
        "benchmark": Decimal("5.6"),
        "yellow": Decimal("3.0"),
        "red": ZERO,
        "direction": "higher",
    },
    {
        "key": "inventory_days",
        "label": "Inventory days",
        "unit": "days",
        "frequency": "Monthly",
        "minimum_months": 1,
        "benchmark": Decimal("50.0"),
        "yellow": Decimal("60.0"),
        "red": Decimal("70.0"),
        "direction": "lower",
    },
    {
        "key": "operating_expense_ratio",
        "label": "Operating expense ratio",
        "unit": "%",
        "frequency": "Monthly",
        "minimum_months": 1,
        "benchmark": Decimal("25.0"),
        "yellow": Decimal("30.0"),
        "red": Decimal("35.0"),
        "direction": "lower",
    },
    {
        "key": "debt_to_equity_ratio",
        "label": "Debt-to-equity",
        "unit": "x",
        "frequency": "Quarterly",
        "minimum_months": 0,
        "benchmark": Decimal("1.00"),
        "yellow": Decimal("2.00"),
        "red": Decimal("3.00"),
        "direction": "lower",
    },
    {
        "key": "dscr",
        "label": "Debt service coverage (DSCR)",
        "unit": "x",
        "frequency": "Quarterly",
        "minimum_months": 3,
        "benchmark": Decimal("1.50"),
        "yellow": Decimal("1.25"),
        "red": Decimal("1.00"),
        "direction": "higher",
    },
)


# Which Financial Health area each scored ratio belongs to.
RATIO_AREAS = {
    "current_ratio": PAYING_BILLS,
    "gross_profit_margin": PROFIT,
    "net_profit_margin": PROFIT,
    "operating_expense_ratio": PROFIT,
    "inventory_days": MONEY_TIED_UP,
    "debt_to_equity_ratio": BORROWING,
    "dscr": BORROWING,
}


def _decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _period_key(value: date) -> int:
    return value.year * 12 + value.month - 1


def _key_date(key: int) -> date:
    return date(key // 12, key % 12 + 1, 1)


def _natural_balance(account: AccountName, debit: Decimal, credit: Decimal) -> Decimal:
    return debit - credit if account in DEBIT_NORMAL_ACCOUNTS else credit - debit


def _equity_total(balances: dict[AccountName, Decimal]) -> Decimal:
    income_balances = sum(
        (
            balances[AccountName.REVENUE],
            balances[AccountName.OTHER_INCOME],
            -balances[AccountName.SALES_RETURNS],
            -balances[AccountName.COGS],
            *(-balances[account] for account in OPERATING_EXPENSE_ACCOUNTS),
            -balances[AccountName.INTEREST_EXPENSE],
            -balances[AccountName.INCOME_TAX_EXPENSE],
        ),
        ZERO,
    )
    return (
        balances[AccountName.OWNER_CAPITAL]
        + balances[AccountName.RETAINED_EARNINGS]
        - balances[AccountName.OWNER_WITHDRAWAL]
        + income_balances
    )


def _ratio_snapshot(balances: dict[AccountName, Decimal]) -> dict[str, Decimal | None]:
    assets = sum(
        (balances[account] for account in CURRENT_ASSET_ACCOUNTS),
        ZERO,
    )
    liabilities = sum(
        (balances[account] for account in CURRENT_LIABILITY_ACCOUNTS),
        ZERO,
    )
    total_assets = sum(
        (
            -balances[AccountName.ACCUMULATED_DEPRECIATION]
            if account == AccountName.ACCUMULATED_DEPRECIATION
            else balances[account]
            for account in (
                set(CURRENT_ASSET_ACCOUNTS)
                | {
                    AccountName.FIXED_ASSETS,
                    AccountName.ACCUMULATED_DEPRECIATION,
                    AccountName.OTHER_LONG_TERM_ASSETS,
                }
            )
        ),
        ZERO,
    )
    debt = sum((balances[account] for account in DEBT_ACCOUNTS), ZERO)
    equity = _equity_total(balances)
    return {
        "current_ratio": _rounded(assets / liabilities) if liabilities else None,
        "debt_to_equity_ratio": _rounded(debt / equity) if equity > ZERO else None,
        "debt_to_asset_ratio": _rounded(debt / total_assets * ONE_HUNDRED)
        if total_assets > ZERO
        else None,
        "inventory": balances[AccountName.INVENTORY],
        "accounts_receivable": balances[AccountName.ACCOUNTS_RECEIVABLE],
        "assets": total_assets,
        "current_assets": assets,
        "current_liabilities": liabilities,
        "debt": debt,
        "equity": equity,
    }


def _period_income(movement: dict[AccountName, Decimal]) -> dict[str, Decimal]:
    revenue = movement[AccountName.REVENUE] - movement[AccountName.SALES_RETURNS]
    gross_profit = (
        movement[AccountName.REVENUE]
        - movement[AccountName.SALES_RETURNS]
        - movement[AccountName.COGS]
    )
    operating_expenses = sum(
        (movement[account] for account in OPERATING_EXPENSE_ACCOUNTS),
        ZERO,
    )
    interest = movement[AccountName.INTEREST_EXPENSE]
    tax = movement[AccountName.INCOME_TAX_EXPENSE]
    net_income = revenue - movement[AccountName.COGS] - operating_expenses - interest - tax
    net_income += movement[AccountName.OTHER_INCOME]
    ebit = net_income + interest + tax
    depreciation = movement[AccountName.DEPRECIATION_EXPENSE]
    ebitda = ebit + depreciation
    return {
        "revenue": revenue,
        "gross_profit": gross_profit,
        "operating_expenses": operating_expenses,
        "interest": interest,
        "tax": tax,
        "net_income": net_income,
        "ebit": ebit,
        "ebitda": ebitda,
        "depreciation": depreciation,
    }


def _monthly_ratios(
    period: dict,
    prior_period: dict | None,
) -> dict[str, Decimal | None]:
    income = period["income"]
    revenue = income["revenue"]
    cogs = period["movement"][AccountName.COGS]
    days = period["days"]
    result: dict[str, Decimal | None] = {
        "current_ratio": period["balances"]["current_ratio"],
        "gross_profit_margin": _rounded(income["gross_profit"] / revenue * ONE_HUNDRED)
        if revenue > ZERO
        else None,
        "net_profit_margin": _rounded(income["net_income"] / revenue * ONE_HUNDRED)
        if revenue > ZERO
        else None,
        "ebitda_margin": _rounded(income["ebitda"] / revenue * ONE_HUNDRED)
        if revenue > ZERO
        else None,
        "operating_expense_ratio": _rounded(income["operating_expenses"] / revenue * ONE_HUNDRED)
        if revenue > ZERO
        else None,
        "inventory_days": _rounded(
            (period["beginning"]["inventory"] + period["balances"]["inventory"])
            / Decimal("2")
            / cogs
            * days
        )
        if cogs > ZERO
        else None,
        "receivable_days": _rounded(
            (period["beginning"]["accounts_receivable"] + period["balances"]["accounts_receivable"])
            / Decimal("2")
            / period["credit_sales"]
            * days
        )
        if period["credit_sales"] > ZERO
        else None,
        "revenue_growth": _rounded(
            (revenue - prior_period["income"]["revenue"])
            / prior_period["income"]["revenue"]
            * ONE_HUNDRED
        )
        if prior_period is not None and prior_period["income"]["revenue"] > ZERO
        else None,
    }
    return result


def _scheduled_principal_by_month(db, business_id, transactions, month_keys) -> dict[int, Decimal]:
    """Principal falling due each month from the loan schedules.

    Loans without a term have no schedule, so the principal actually repaid that
    month is used for them instead.
    """
    reversed_ids = {t.reversal_of_id for t in transactions if t.reversal_of_id is not None}
    repaid: dict[int, list[tuple[int, Decimal]]] = {}
    for transaction in transactions:
        if transaction.transaction_type != "loan_repayment" or transaction.loan_id is None:
            continue
        if transaction.reversal_of_id is not None or transaction.id in reversed_ids:
            continue
        principal = _decimal(transaction.amount) - _decimal(transaction.interest_amount)
        repaid.setdefault(transaction.loan_id, []).append(
            (_period_key(transaction.transaction_date), principal)
        )

    due: dict[int, Decimal] = {}
    loans = db.query(LoanRecord).filter(LoanRecord.business_id == business_id).all()
    for loan in loans:
        if loan.origin_transaction_id is not None and loan.origin_transaction_id in reversed_ids:
            continue
        payments = repaid.get(loan.id, [])
        for key in month_keys:
            outstanding = _decimal(loan.principal) - sum(
                (amount for paid_key, amount in payments if paid_key < key), ZERO
            )
            scheduled = loan_schedule.principal_due(loan, key, outstanding)
            if scheduled is None:
                scheduled = sum((amount for paid_key, amount in payments if paid_key == key), ZERO)
            if scheduled:
                due[key] = due.get(key, ZERO) + scheduled
    return due


def _journal_months(db, business_id, today: date) -> tuple[list[dict], int, dict]:
    return get_cached(db, ("journal_months", business_id, today), lambda: _load_journal_months(db, business_id, today))


def _load_journal_months(db, business_id, today: date) -> tuple[list[dict], int, dict]:
    entries = (
        db.query(JournalEntry.entry_date, JournalLine.account_name, JournalLine.debit, JournalLine.credit)
        .join(JournalLine, JournalLine.journal_entry_id == JournalEntry.id)
        .filter(JournalEntry.business_id == business_id)
        .order_by(JournalEntry.entry_date, JournalEntry.id)
        .all()
    )
    position = (
        db.query(OpeningPosition)
        .filter(OpeningPosition.business_id == business_id)
        .first()
    )
    first_entry_date = min((row[0] for row in entries), default=None)
    opening_date = (
        position.as_of_date
        if position is not None and position.as_of_date is not None
        else first_entry_date
    )
    if opening_date is None:
        empty_balances = {account: ZERO for account in AccountName}
        return [], 0, _ratio_snapshot(empty_balances)

    first_key = _period_key(opening_date) + 1
    last_completed_key = _period_key(today) - 1
    onboarding_balances = {account: ZERO for account in AccountName}
    for entry_date, account_name, debit, credit in entries:
        if entry_date > opening_date:
            break
        account = AccountName(account_name)
        onboarding_balances[account] += _natural_balance(
            account, _decimal(debit), _decimal(credit)
        )
    if first_key > last_completed_key:
        return [], 0, _ratio_snapshot(onboarding_balances)

    movements: dict[int, dict[AccountName, Decimal]] = {}
    balance = {account: ZERO for account in AccountName}
    end_balances: dict[int, dict[AccountName, Decimal]] = {}
    entry_index = 0
    for key in range(_period_key(opening_date), last_completed_key + 1):
        month_start = _key_date(key)
        next_month = _key_date(key + 1)
        movement = {account: ZERO for account in AccountName}
        while entry_index < len(entries) and entries[entry_index][0] < next_month:
            entry_date, account_name, debit, credit = entries[entry_index]
            account = AccountName(account_name)
            change = _natural_balance(account, _decimal(debit), _decimal(credit))
            balance[account] += change
            if _period_key(entry_date) == key:
                movement[account] += change
            entry_index += 1
        end_balances[key] = dict(balance)
        if key >= first_key:
            movements[key] = movement

    transactions = (
        db.query(Transaction)
        .filter(Transaction.business_id == business_id)
        .all()
    )
    credit_sales: dict[int, Decimal] = {}
    for transaction in transactions:
        key = _period_key(transaction.transaction_date)
        sign = Decimal("-1") if transaction.reversal_of_id is not None else Decimal("1")
        if transaction.transaction_type in {"sale", "product_sale"}:
            paid = transaction.amount if transaction.amount_paid is None else transaction.amount_paid
            credit_sales[key] = credit_sales.get(key, ZERO) + max(
                ZERO, _decimal(transaction.amount) - _decimal(paid)
            ) * sign
    principal_due = _scheduled_principal_by_month(
        db, business_id, transactions, range(first_key, last_completed_key + 1)
    )

    periods = []
    beginning = {account: ZERO for account in AccountName}
    for key in range(first_key, last_completed_key + 1):
        if key - 1 in end_balances:
            beginning = end_balances[key - 1]
        movement = movements.get(key, {account: ZERO for account in AccountName})
        ending = end_balances.get(key, dict(beginning))
        days = monthrange(key // 12, key % 12 + 1)[1]
        periods.append(
            {
                "key": key,
                "month": _key_date(key),
                "days": Decimal(days),
                "beginning": {
                    "inventory": beginning[AccountName.INVENTORY],
                    "accounts_receivable": beginning[AccountName.ACCOUNTS_RECEIVABLE],
                },
                "movement": movement,
                "income": _period_income(movement),
                "balances": _ratio_snapshot(ending),
                "credit_sales": credit_sales.get(key, ZERO),
                "principal_due": principal_due.get(key, ZERO),
            }
        )
    return periods, len(periods), _ratio_snapshot(onboarding_balances)


def _quarterly_history(monthly_periods: list[dict]) -> list[dict]:
    quarters = []
    for start in range(0, len(monthly_periods) - 2, 3):
        months = monthly_periods[start : start + 3]
        quarter_income = {
            key: sum((month["income"][key] for month in months), ZERO)
            for key in ("revenue", "gross_profit", "operating_expenses", "interest", "tax", "net_income", "ebit", "ebitda", "depreciation")
        }
        final = months[-1]
        # DSCR denominator: principal scheduled in the quarter + interest for the quarter.
        snapshot = {
            **final["balances"],
            "period_income": quarter_income,
            "debt_service": sum((month["principal_due"] for month in months), ZERO)
            + quarter_income["interest"],
            "month": final["month"],
        }
        snapshot["interest_coverage"] = (
            _rounded(quarter_income["ebit"] / quarter_income["interest"])
            if quarter_income["interest"] > ZERO
            else None
        )
        snapshot["dscr"] = (
            _rounded(quarter_income["ebitda"] / snapshot["debt_service"])
            if snapshot["debt_service"] > ZERO
            else None
        )
        quarters.append(snapshot)
    return quarters


def _baseline_status(definition: dict, value: Decimal, baseline: Decimal) -> str | None:
    """Status against the business's own recent average, or None when it cannot be compared."""
    adverse = baseline - value if definition["direction"] == "higher" else value - baseline
    if baseline == ZERO and definition["unit"] == "%":
        if adverse > Decimal("20"):
            return "red"
        if adverse > Decimal("10"):
            return "yellow"
        return "green"
    if baseline != ZERO:
        if adverse > abs(baseline) * Decimal("0.20"):
            return "red"
        if adverse > abs(baseline) * Decimal("0.10"):
            return "yellow"
        return "green"
    return None


def _status(definition: dict, value: Decimal, baseline: Decimal | None, use_baseline: bool) -> str:
    # Stage 2 compares with own history; the industry benchmark stays as the
    # secondary reference whenever there is not yet enough history for a baseline.
    guide = _guide_status(definition, value)
    if use_baseline and baseline is not None:
        own = _baseline_status(definition, value, baseline)
        if own is not None:
            # A drop from an unusually strong level is worth watching, but not acting on
            # while the value is still healthy by the guide.
            return "yellow" if own == "red" and guide == "green" else own
    return guide


def _guide_status(definition: dict, value: Decimal) -> str:
    direction = definition["direction"]
    if direction == "higher":
        if value <= definition["red"]:
            return "red"
        if value <= definition["yellow"]:
            return "yellow"
    else:
        if value >= definition["red"]:
            return "red"
        if value >= definition["yellow"]:
            return "yellow"
    return "green"


def _primary_value(key: str, onboarding: dict, periods: list[dict], quarters: list[dict]):
    if key == "current_ratio":
        if periods:
            return periods[-1]["balances"][key], periods[-1]["month"]
        return onboarding[key], None
    if key in {"debt_to_equity_ratio", "debt_to_asset_ratio"}:
        if quarters:
            return quarters[-1][key], quarters[-1]["month"]
        return onboarding[key], None
    if key in {"interest_coverage", "dscr"}:
        available_quarters = [quarter for quarter in quarters if quarter.get(key) is not None]
        if available_quarters:
            return available_quarters[-1][key], available_quarters[-1]["month"]
        return None, None
    if key == "revenue_growth":
        if len(periods) < 2:
            return None, None
        return _monthly_ratios(periods[-1], periods[-2])[key], periods[-1]["month"]
    available = [period for period in periods if _monthly_ratios(period, None).get(key) is not None]
    if not available:
        return None, None
    current_period = periods[-1]
    prior_period = periods[-2] if len(periods) > 1 else None
    return _monthly_ratios(current_period, prior_period).get(key), current_period["month"]


def _money(value) -> Decimal:
    return _rounded(Decimal(value))


def _breakdown(key: str, periods: list[dict], quarters: list[dict]) -> list[dict]:
    """The money figures behind a ratio, from the same period as its value, for the owner view."""
    if key in {"gross_profit_margin", "net_profit_margin", "operating_expense_ratio", "inventory_days"} and periods:
        period = periods[-1]
        income = period["income"]
        cogs = period["movement"][AccountName.COGS]
        if key == "gross_profit_margin":
            return [
                {"label": "Sales", "amount": _money(income["revenue"])},
                {"label": "Cost of goods sold", "amount": _money(-cogs)},
                {"label": "Kept after paying for goods", "amount": _money(income["gross_profit"]), "total": True},
            ]
        if key == "net_profit_margin":
            return [
                {"label": "Sales", "amount": _money(income["revenue"])},
                {"label": "All costs", "amount": _money(income["net_income"] - income["revenue"])},
                {"label": "Profit", "amount": _money(income["net_income"]), "total": True},
            ]
        if key == "operating_expense_ratio":
            return [
                {"label": "Sales", "amount": _money(income["revenue"])},
                {"label": "Running costs (rent, wages, bills…)", "amount": _money(income["operating_expenses"]), "total": True},
            ]
        return [
            {"label": "Stock on hand at month end", "amount": _money(period["balances"]["inventory"])},
            {"label": "Cost of goods sold this month", "amount": _money(cogs)},
        ]
    if key == "current_ratio" and periods:
        balances = periods[-1]["balances"]
        return [
            {"label": "Cash, money owed to you and stock", "amount": _money(balances["current_assets"])},
            {"label": "Bills and loan payments due within a year", "amount": _money(balances["current_liabilities"])},
        ]
    if key == "debt_to_equity_ratio" and quarters:
        return [
            {"label": "Loans", "amount": _money(quarters[-1]["debt"])},
            {"label": "Owner's money in the business", "amount": _money(quarters[-1]["equity"])},
        ]
    if key == "dscr":
        available = [quarter for quarter in quarters if quarter.get("dscr") is not None]
        if available:
            quarter = available[-1]
            return [
                {"label": "Earnings over the last 3 months (before interest, tax and wear)", "amount": _money(quarter["period_income"]["ebitda"])},
                {"label": "Loan payments due (repayments + interest)", "amount": _money(quarter["debt_service"])},
            ]
    return []



# Plain wording for the "What to do now" list: what was found, why it usually happens, and
# what to do (comma-separated steps; the first one is the headline).
RATIO_ADVICE = {
    "gross_profit_margin": (
        "Too little is kept after paying for goods",
        "Goods cost more, prices were cut, or more stock was wasted or given away.",
        "Check what suppliers now charge, raise prices on best sellers, cut waste and free extras.",
    ),
    "net_profit_margin": (
        "Little or no profit is left after all costs",
        "Costs grew faster than sales, or there was one large cost this month.",
        "List this month's biggest costs, delay spending that can wait, check prices still cover all costs.",
    ),
    "operating_expense_ratio": (
        "Running costs are taking too much of sales",
        "Rent, wages or other bills went up, or sales went down.",
        "Compare this month's running costs with a usual month, cut or delay non-essential spending, look for ways to lift sales.",
    ),
    "current_ratio": (
        "Not much money to cover bills due soon",
        "Cash went on stock, equipment or loan payments, or bills have built up.",
        "List the bills due in the next 30 days, chase customers who owe you, hold off on big purchases.",
    ),
    "inventory_days": (
        "Stock is taking too long to sell",
        "Too much was ordered, or some items sell slowly.",
        "Order smaller amounts more often, discount slow-selling items, stop reordering what does not sell.",
    ),
    "debt_to_equity_ratio": (
        "Loans are high compared with the owner's money",
        "New borrowing, or the owner's share fell from losses or money taken out.",
        "Avoid taking new loans, keep profit in the business, take out less for personal use.",
    ),
    "dscr": (
        "Earnings barely cover loan payments",
        "Earnings fell, or loan payments went up.",
        "Talk to the lender early about the payment plan, avoid new loans, focus on bringing in cash from sales.",
    ),
}


# Used instead of the first RATIO_ADVICE line when the value is still fine by the guide and is
# flagged only because it is worse than the business's own usual level.
RATIO_WORSE_THAN_USUAL = {
    "gross_profit_margin": "Less is kept after paying for goods than usual",
    "net_profit_margin": "Profit is lower than usual",
    "operating_expense_ratio": "Running costs are higher than usual",
    "current_ratio": "Less money than usual to cover bills due soon",
    "inventory_days": "Stock is taking longer to sell than usual",
    "debt_to_equity_ratio": "Loans are higher than usual compared with the owner's money",
    "dscr": "Earnings cover loan payments less well than usual",
}


def build_ratio_framework(db, business_id, today: date | None = None) -> dict:
    """Calculate scheduled ratios and stage-aware comparisons from posted ledger entries."""
    today = today or date.today()
    periods, completed_months, onboarding = _journal_months(db, business_id, today)
    quarters = _quarterly_history(periods)
    stage = "external_benchmark" if completed_months <= 6 else "own_baseline"
    ratio_rows = []
    signals = []

    for definition in RATIO_DEFINITIONS:
        key = definition["key"]
        required = definition["minimum_months"]
        quarterly = definition["frequency"] == "Quarterly"
        if completed_months < required:
            value, period_date, available = None, None, False
        elif quarterly and key == "dscr":
            value, period_date = _primary_value(key, onboarding, periods, quarters)
            available = completed_months >= 3 and value is not None
        else:
            value, period_date = _primary_value(key, onboarding, periods, quarters)
            available = value is not None

        series = []
        if quarterly:
            series = [quarter.get(key) for quarter in quarters if quarter.get(key) is not None]
        else:
            for index, period in enumerate(periods):
                previous = periods[index - 1] if index > 0 else None
                ratio = _monthly_ratios(period, previous).get(key)
                if ratio is not None:
                    series.append(ratio)

        prior_history = series[:-1]
        baseline = (
            _rounded(sum(prior_history[-3:], ZERO) / Decimal(len(prior_history[-3:])))
            if len(prior_history) >= 3
            else None
        )
        use_baseline = (
            stage == "own_baseline"
            and baseline is not None
            and (baseline != ZERO or definition["unit"] == "%")
        )
        status = (
            _status(definition, value, baseline, use_baseline)
            if available and value is not None
            else "unavailable"
        )
        ratio_rows.append(
            {
                "key": key,
                "label": definition["label"],
                "value": value,
                "unit": definition["unit"],
                "frequency": definition["frequency"],
                "status": status,
                "available": available,
                "period": period_date.isoformat() if period_date is not None else None,
                "comparison_value": baseline if use_baseline else definition["benchmark"],
                "comparison_type": (
                    "own_baseline"
                    if use_baseline
                    else "industry_reference_while_baseline_builds"
                    if stage == "own_baseline"
                    else "industry_reference"
                ),
                "benchmark": definition["benchmark"],
                "yellow": definition["yellow"],
                "red": definition["red"],
                "direction": definition["direction"],
                "baseline_periods": min(3, len(prior_history)),
                "breakdown": _breakdown(key, periods, quarters) if available else [],
            }
        )
        if available and value is not None and status in {"yellow", "red"}:
            signals.append(
                {
                    "category": RATIO_AREAS[key],
                    "severity": "high" if status == "red" else "medium",
                    "metric": key,
                    "value": value,
                    "threshold": baseline if use_baseline else definition["yellow"],
                    "detected_pattern": (
                        RATIO_WORSE_THAN_USUAL[key]
                        if use_baseline and _guide_status(definition, value) == "green"
                        else RATIO_ADVICE[key][0]
                    ),
                    "supporting_indicator": (
                        f"{definition['frequency']} ratio · {ratio_rows[-1]['comparison_type'].replace('_', ' ')}"
                    ),
                    "explanation": RATIO_ADVICE[key][1],
                    "suggested_action": RATIO_ADVICE[key][2],
                }
            )

    return {
        "stage": stage,
        "completed_months": completed_months,
        "comparison_primary": "Own history" if stage == "own_baseline" else "Industry benchmark",
        "comparison_secondary": "Industry benchmark" if stage == "own_baseline" else None,
        "quarterly_review_available": completed_months >= 3,
        "ratios": ratio_rows,
        "signals": signals,
    }
