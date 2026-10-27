"""Over-indebtedness status and borrowing capacity.

Uses the debt thresholds of the FINEXT Ratio and Health Manager:
  debt-to-equity   benchmark 1.0x   watch >= 2.0x   act >= 3.0x
  debt-to-asset    benchmark 40%    watch >= 50%    act >= 70%
  debt service     benchmark 1.5x   watch <= 1.25x  act <= 1.0x   (EBITDA / scheduled principal + interest)
  interest cover   benchmark 5.0x   watch <= 3.0x   act <= 1.5x
plus one solvency test: debts larger than assets (equity at or below zero).

Over-indebted = any test in its act zone; approaching = any test in its watch zone.
Borrowing capacity is the extra debt and extra monthly payment that keep every
test out of its watch zone ("maximum") or at its benchmark ("comfortable").
Debt is loans received (lease obligations are not counted), as in the ratio sheet.
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.tables.account_balance import AccountName
from app.tables.loan import LoanRecord
from app.tables.transaction import Transaction
from app.services import loan_schedule
from app.services.financial_statements import _journal_totals
from app.services.financial_ratios import (
    CURRENT_ASSET_ACCOUNTS,
    DEBT_ACCOUNTS,
    _equity_total,
    _journal_months,
    _period_key,
)

ZERO = Decimal("0")
CENT = Decimal("0.01")
HUNDRED = Decimal("100")
EARNINGS_MONTHS = 3

LIMITS = {
    # key: (comfortable, maximum) - the benchmark and the watch line
    "debt_to_equity": (Decimal("1.0"), Decimal("2.0")),
    "debt_to_asset": (Decimal("0.40"), Decimal("0.50")),
    "debt_service_coverage": (Decimal("1.5"), Decimal("1.25")),
}
THRESHOLDS = {
    # key: (direction, watch, act)
    "debt_to_equity": ("lower", Decimal("2.0"), Decimal("3.0")),
    "debt_to_asset": ("lower", Decimal("50"), Decimal("70")),
    "debt_service_coverage": ("higher", Decimal("1.25"), Decimal("1.0")),
    "interest_coverage": ("higher", Decimal("3.0"), Decimal("1.5")),
}


def _r(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _zone(key: str, value: Decimal | None) -> str:
    if value is None:
        return "unavailable"
    direction, watch, act = THRESHOLDS[key]
    if direction == "lower":
        return "red" if value >= act else "yellow" if value >= watch else "green"
    return "red" if value <= act else "yellow" if value <= watch else "green"


def _position(db, business_id) -> dict:
    """Debt, assets and equity from posted journal lines, like the ratio framework."""
    raw = _journal_totals(db, business_id)
    balances = {account: raw[account.value] for account in AccountName}
    assets = sum((balances[a] for a in CURRENT_ASSET_ACCOUNTS), ZERO) + (
        balances[AccountName.FIXED_ASSETS]
        - balances[AccountName.ACCUMULATED_DEPRECIATION]
        + balances[AccountName.OTHER_LONG_TERM_ASSETS]
    )
    return {
        "debt": sum((balances[a] for a in DEBT_ACCOUNTS), ZERO),
        "assets": assets,
        "equity": _equity_total(balances),
    }


def _monthly_debt_service(db, business_id, today: date, recent_periods: list[dict]) -> Decimal:
    """Principal falling due this month on the loan schedules, plus average monthly interest."""
    key = _period_key(today)
    recent_keys = {period["key"] for period in recent_periods}
    reversed_ids = {
        row[0]
        for row in db.query(Transaction.reversal_of_id)
        .filter(Transaction.business_id == business_id, Transaction.reversal_of_id.isnot(None))
        .all()
    }
    repaid_recently: dict[int, Decimal] = {}
    for txn in db.query(Transaction).filter(
        Transaction.business_id == business_id, Transaction.transaction_type == "loan_repayment"
    ):
        if txn.reversal_of_id is not None or txn.id in reversed_ids or txn.loan_id is None:
            continue
        if _period_key(txn.transaction_date) in recent_keys:
            principal = Decimal(str(txn.amount)) - Decimal(str(txn.interest_amount or 0))
            repaid_recently[txn.loan_id] = repaid_recently.get(txn.loan_id, ZERO) + principal

    principal_due = ZERO
    for loan in db.query(LoanRecord).filter(LoanRecord.business_id == business_id):
        outstanding = Decimal(str(loan.outstanding_balance or 0))
        if outstanding <= ZERO:
            continue
        scheduled = loan_schedule.principal_due(loan, key, outstanding)
        if scheduled is None:  # no term recorded: use what has actually been repaid lately
            scheduled = repaid_recently.get(loan.id, ZERO) / Decimal(max(1, len(recent_periods)))
        principal_due += scheduled

    months = max(1, len(recent_periods))
    interest = sum((period["income"]["interest"] for period in recent_periods), ZERO) / Decimal(months)
    return principal_due + interest


def _ratios(debt: Decimal, assets: Decimal, equity: Decimal, ebitda: Decimal | None,
            service: Decimal, ebit: Decimal | None, interest: Decimal) -> dict:
    return {
        "debt_to_equity": _r(debt / equity) if equity > ZERO else None,
        "debt_to_asset": _r(debt / assets * HUNDRED) if assets > ZERO else None,
        "debt_service_coverage": _r(ebitda / service) if ebitda is not None and service > ZERO else None,
        "interest_coverage": _r(ebit / interest) if ebit is not None and interest > ZERO else None,
    }


CHECK_LABELS = {
    "debt_to_equity": ("Debt-to-equity", "x", "2.0x", "3.0x"),
    "debt_to_asset": ("Debt-to-asset", "%", "50%", "70%"),
    "debt_service_coverage": ("Debt service coverage", "x", "1.25x", "1.0x"),
    "interest_coverage": ("Interest coverage", "x", "3.0x", "1.5x"),
}


def _checks(position: dict, ratios: dict) -> list[dict]:
    checks = [
        {
            "key": "solvency",
            "label": "Debts covered by assets",
            "value": _r(position["equity"]),
            "unit": "money",
            "status": "red" if position["equity"] <= ZERO and position["debt"] > ZERO else "green",
            "rule": "Act when total debts are larger than total assets (equity at or below zero).",
        }
    ]
    for key, (label, unit, watch, act) in CHECK_LABELS.items():
        direction = THRESHOLDS[key][0]
        word = "at or above" if direction == "lower" else "at or below"
        checks.append(
            {
                "key": key,
                "label": label,
                "value": ratios[key],
                "unit": unit,
                "status": _zone(key, ratios[key]),
                "rule": f"Watch {word} {watch}; act {word} {act}.",
            }
        )
    return checks


def _over_indebtedness(position: dict, checks: list[dict]) -> dict:
    if position["debt"] <= ZERO:
        return {"status": "no_debt", "label": "No debt", "reasons": ["The business has no loans recorded."]}
    red = [c["label"] for c in checks if c["status"] == "red"]
    yellow = [c["label"] for c in checks if c["status"] == "yellow"]
    if red:
        return {"status": "over_indebted", "label": "Over-indebted", "reasons": [f"{name} is in the act zone" for name in red]}
    if yellow:
        return {"status": "approaching", "label": "Approaching over-indebtedness", "reasons": [f"{name} is in the watch zone" for name in yellow]}
    return {"status": "healthy", "label": "Not over-indebted", "reasons": ["Every debt test is within range."]}


def _debt_headroom(position: dict, de_limit: Decimal, da_limit: Decimal) -> Decimal:
    """Extra debt allowed before debt-to-equity or debt-to-asset reaches the limit.

    Borrowing adds the same amount to cash (assets) and to debt; equity does not change.
    """
    debt, assets, equity = position["debt"], position["assets"], position["equity"]
    by_equity = de_limit * equity - debt if equity > ZERO else ZERO
    by_assets = (da_limit * assets - debt) / (1 - da_limit)
    return max(ZERO, min(by_equity, by_assets))


def _payment_headroom(ebitda: Decimal, service: Decimal, coverage: Decimal) -> Decimal:
    return max(ZERO, ebitda / coverage - service)


def build_debt_assessment(db, business_id, today: date | None = None) -> dict:
    today = today or date.today()
    periods, completed, _ = _journal_months(db, business_id, today)
    position = _position(db, business_id)
    recent = periods[-EARNINGS_MONTHS:]
    enough_history = len(recent) == EARNINGS_MONTHS
    months = Decimal(max(1, len(recent)))
    ebitda = sum((p["income"]["ebitda"] for p in recent), ZERO) / months if recent else None
    ebit = sum((p["income"]["ebit"] for p in recent), ZERO) / months if recent else None
    interest = sum((p["income"]["interest"] for p in recent), ZERO) / months if recent else ZERO
    service = _monthly_debt_service(db, business_id, today, recent)
    # As in the ratio sheet, coverage ratios start after the first complete quarter;
    # debt-to-equity, debt-to-asset and solvency apply from onboarding.
    coverage_ebitda = ebitda if enough_history else None
    coverage_ebit = ebit if enough_history else None
    ratios = _ratios(
        position["debt"], position["assets"], position["equity"], coverage_ebitda, service, coverage_ebit, interest
    )
    checks = _checks(position, ratios)
    status = _over_indebtedness(position, checks)

    capacity = {
        "comfortable": {
            "additional_debt": _r(_debt_headroom(position, *(LIMITS[k][0] for k in ("debt_to_equity", "debt_to_asset")))),
            "additional_monthly_payment": _r(_payment_headroom(ebitda, service, LIMITS["debt_service_coverage"][0])) if ebitda is not None else None,
        },
        "maximum": {
            "additional_debt": _r(_debt_headroom(position, *(LIMITS[k][1] for k in ("debt_to_equity", "debt_to_asset")))),
            "additional_monthly_payment": _r(_payment_headroom(ebitda, service, LIMITS["debt_service_coverage"][1])) if ebitda is not None else None,
        },
    }
    for level in capacity.values():
        payment = level["additional_monthly_payment"]
        # Principal only, equal monthly instalments; interest would lower these amounts.
        level["by_term"] = {
            str(term): _r(min(level["additional_debt"], payment * term)) if payment is not None else None
            for term in (12, 24, 36)
        }

    reasons = []
    if not enough_history:
        recommendation, label = "insufficient_history", "Not enough history yet"
        reasons.append(f"Borrowing capacity needs {EARNINGS_MONTHS} complete months of records ({len(recent)} so far).")
    elif status["status"] == "over_indebted":
        recommendation, label = "do_not_borrow", "Don't borrow more"
        reasons += status["reasons"]
    elif ebitda is None or ebitda <= ZERO:
        recommendation, label = "do_not_borrow", "Don't borrow more"
        reasons.append("The business is not generating cash earnings (EBITDA) to repay a loan.")
    elif capacity["maximum"]["additional_debt"] <= ZERO or capacity["maximum"]["additional_monthly_payment"] <= ZERO:
        recommendation, label = "do_not_borrow", "Don't borrow more"
        reasons.append("Any new loan would push a debt test into its watch zone.")
    elif status["status"] == "approaching" or capacity["comfortable"]["additional_debt"] <= ZERO \
            or capacity["comfortable"]["additional_monthly_payment"] <= ZERO:
        recommendation, label = "caution", "Borrow with caution"
        reasons += [r for r in status["reasons"] if status["status"] == "approaching"]
        reasons.append("Only a small loan fits before the debt tests reach their watch zone; stay within the maximum shown.")
    else:
        recommendation, label = "can_borrow", "Can borrow"
        reasons.append("All debt tests are within range, with room for a new loan up to the comfortable amount.")

    return {
        "over_indebtedness": {**status, "checks": checks},
        "borrowing": {
            "recommendation": recommendation,
            "label": label,
            "reasons": reasons,
            "capacity": capacity,
        },
        "basis": {
            "months_used": len(recent),
            "completed_months": completed,
            "debt": _r(position["debt"]),
            "total_assets": _r(position["assets"]),
            "equity": _r(position["equity"]),
            "monthly_ebitda": _r(ebitda) if ebitda is not None else None,
            "monthly_debt_service": _r(service),
        },
        "note": (
            "Capacity uses equal monthly principal instalments and recent average interest; a new loan's "
            "own interest and fees would lower it. This is a planning guide, not a lending decision."
        ),
    }


def project_new_loan(assessment: dict, amount: Decimal, monthly_payment: Decimal) -> dict:
    """The debt tests after taking a loan of `amount` repaid at `monthly_payment` a month."""
    basis = assessment["basis"]
    debt = basis["debt"] + amount
    assets = basis["total_assets"] + amount
    equity = basis["equity"]
    service = basis["monthly_debt_service"] + monthly_payment
    ebitda = basis["monthly_ebitda"]
    after = {
        "debt_to_equity": _r(debt / equity) if equity > ZERO else None,
        "debt_to_asset": _r(debt / assets * HUNDRED) if assets > ZERO else None,
        "debt_service_coverage": _r(ebitda / service) if ebitda is not None and service > ZERO else None,
    }
    zones = {key: _zone(key, value) for key, value in after.items()}
    if equity <= ZERO or "red" in zones.values() or ebitda is None or ebitda <= ZERO:
        verdict = "Would over-indebt the business"
    elif "yellow" in zones.values():
        verdict = "Caution: pushes debt into the watch zone"
    else:
        verdict = "Fits within the debt limits"
    return {"after": after, "zones": zones, "verdict": verdict}
