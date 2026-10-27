from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.services.monthly_history import build_monthly_history

D = Decimal


def _txn(kind, day, amount, paid=None, quantity=None):
    return SimpleNamespace(
        transaction_type=kind,
        transaction_date=day,
        amount=D(amount),
        amount_paid=None if paid is None else D(paid),
        quantity=None if quantity is None else D(quantity),
    )


def simulate_business(months=8):
    """Forward-simulates a deteriorating business with its own explicit arithmetic.
    Returns (transactions, expected month-end values, final balances)."""
    cash, ap, debt, equity = D(5000), D(0), D(3000), D(2000)
    txns, expected = [], []
    owed_by_customers = D(0)

    for m in range(months):
        d = date(2026, 1 + m, 10)
        sale = 10000 - 1200 * m
        received = int(sale * 0.7)
        cogs = int(sale * 0.4)
        opex = 6000 + 150 * m
        opex_paid = opex - 300 * m
        txns += [
            _txn("sale", d, sale, received),
            _txn("inventory_sold", d, cogs),
            _txn("operating_expense", d, opex, opex_paid),
            _txn("inventory_purchase", d, 2500, 2000),
            _txn("supplier_payment", d, 400, 400),
            _txn("loan_repayment", d, 300, 300),
            _txn("loan_interest_payment", d, 40, 40),
            _txn("owner_withdrawal", d, 500, 500),
        ]
        if owed_by_customers:
            txns.append(_txn("customer_payment", d, owed_by_customers, owed_by_customers))
            cash += owed_by_customers
        ocf = (received + int(owed_by_customers)) - opex_paid - 2000 - 400 - 40
        cash += received - opex_paid - 2000 - 400 - 300 - 40 - 500
        ap += (opex - opex_paid) + 500 - 400
        debt -= 300
        equity += sale - cogs - opex - 40 - 500
        owed_by_customers = D(sale - received)
        expected.append(
            {"cash": cash, "ap": ap, "debt": debt, "equity": equity, "revenue": sale, "ocf": ocf}
        )
    return txns, expected, {"cash": cash, "accounts_payable": ap, "debt": debt, "equity": equity}


def test_month_ends_match_forward_simulation():
    txns, expected, current = simulate_business(8)
    history = build_monthly_history(txns, current, today=date(2026, 9, 15))

    assert len(history) == 8
    for snap, exp in zip(history, expected):
        assert round(snap["cash"], 2) == float(exp["cash"])
        assert round(snap["accounts_payable"], 2) == float(exp["ap"])
        assert round(snap["debt"], 2) == float(exp["debt"])
        assert round(snap["equity"], 2) == float(exp["equity"])
        assert round(snap["revenue"], 2) == exp["revenue"]
        assert round(snap["operating_cash_flow"], 2) == exp["ocf"]


def test_current_partial_month_is_excluded():
    txns, _, current = simulate_business(8)
    # "Today" is inside the last transaction month, so that month is incomplete.
    history = build_monthly_history(txns, current, today=date(2026, 8, 20))
    assert history[-1]["month"] == "2026-07"
    assert len(history) == 7


def test_no_transactions_returns_empty():
    assert build_monthly_history([], {"cash": 0, "accounts_payable": 0, "debt": 0, "equity": 0}) == []


def test_inactive_month_is_kept_as_zero_revenue():
    txns = [_txn("sale", date(2026, 1, 5), 1000, 1000), _txn("sale", date(2026, 3, 5), 1000, 1000)]
    current = {"cash": 2000, "accounts_payable": 0, "debt": 0, "equity": 2000}
    history = build_monthly_history(txns, current, today=date(2026, 4, 10))
    assert [s["month"] for s in history] == ["2026-01", "2026-02", "2026-03"]
    assert history[1]["revenue"] == 0.0


def test_missing_amount_paid_means_fully_paid():
    # Same rule as accounting.resolve_paid.
    txns = [_txn("sale", date(2026, 1, 5), 1000), _txn("operating_expense", date(2026, 1, 6), 400)]
    current = {"cash": 600, "accounts_payable": 0, "debt": 0, "equity": 600}
    month = build_monthly_history(txns, current, today=date(2026, 2, 10))[0]
    assert month["operating_cash_flow"] == 600.0
    assert month["accounts_payable"] == 0.0


def test_inventory_adjustment_follows_accounting_rules():
    # A stock count adjusts COGS in either direction and never moves cash.
    txns = [
        _txn("inventory_adjustment", date(2026, 1, 5), 300, quantity=5),
        _txn("inventory_adjustment", date(2026, 1, 6), 100, quantity=-2),
    ]
    current = {"cash": 0, "accounts_payable": 0, "debt": 0, "equity": 200}
    month = build_monthly_history(txns, current, today=date(2026, 2, 10))[0]
    assert month["revenue"] == 0.0
    assert month["net_income"] == 200.0
    assert month["operating_cash_flow"] == 0.0
    assert month["equity"] == 200.0