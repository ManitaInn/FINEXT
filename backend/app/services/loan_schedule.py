"""Straight-line repayment schedule for loan records.

A loan of `principal` over `term_months` is repaid in equal monthly principal
instalments, starting the month after the loan was received. Loans without a
term (opening balances entered before terms were captured) have no schedule.
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
CENT = Decimal("0.01")


def month_key(value: date) -> int:
    return value.year * 12 + value.month - 1


def monthly_principal(loan) -> Decimal | None:
    if not loan.term_months:
        return None
    return (Decimal(loan.principal) / loan.term_months).quantize(CENT, rounding=ROUND_HALF_UP)


def last_instalment_key(loan) -> int | None:
    if not loan.term_months:
        return None
    return month_key(loan.start_date) + loan.term_months


def principal_due(loan, key: int, outstanding_at_month_start: Decimal) -> Decimal | None:
    """Principal scheduled for month `key`, capped at what is still owed; None without a term."""
    instalment = monthly_principal(loan)
    if instalment is None:
        return None
    last_key = last_instalment_key(loan)
    if outstanding_at_month_start <= ZERO or key <= month_key(loan.start_date) or key > last_key:
        return ZERO
    if key == last_key:
        return outstanding_at_month_start
    return min(instalment, outstanding_at_month_start)


def due_within_twelve_months(loan, as_of: date) -> Decimal | None:
    """Principal of the outstanding balance falling due in the 12 months after `as_of`."""
    instalment = monthly_principal(loan)
    if instalment is None:
        return None
    outstanding = Decimal(loan.outstanding_balance)
    remaining_months = last_instalment_key(loan) - month_key(as_of)
    if remaining_months <= 12:
        return max(outstanding, ZERO)
    return min(outstanding, instalment * 12)
