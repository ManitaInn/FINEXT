from decimal import Decimal, ROUND_HALF_UP

from app.tables.account_balance import AccountName
from app.services.accounting import ensure_balances
from app.services.financial_statements import (
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
)
from app.services.ai_triggers import build_trigger_signals
from app.services.debt_capacity import build_debt_assessment, project_new_loan
from app.services.financial_ratios import (
    CURRENT_LIABILITY_ACCOUNTS,
    DEBT_ACCOUNTS,
    build_ratio_framework,
)
from app.services.monthly_history import get_monthly_history

ZERO = Decimal("0")
ONE_HUNDRED = Decimal("100")
TWO_DECIMALS = Decimal("0.01")


def _decimal(value) -> Decimal:
    if value is None:
        return ZERO
    return Decimal(str(value))


def _round_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


def _safe_percent(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator in (None, ZERO):
        return ZERO
    return _round_money((numerator / denominator) * ONE_HUNDRED)


def _fetch_account_balance(balances: dict[str, object], account_name: str) -> Decimal:
    row = balances.get(account_name)
    if row is None:
        return ZERO
    return _decimal(getattr(row, "balance", ZERO))


def _relative_change(current: Decimal, previous: Decimal) -> Decimal | None:
    if previous <= ZERO:
        return None
    return (current - previous) / previous


def _trend_signals(monthly_history: list[dict]) -> tuple[list[dict], dict]:
    """Return explainable recent trends; no trend is inferred from a zero baseline."""
    signals = []
    trends = {
        "months_available": len(monthly_history),
        "revenue_change_pct": None,
        "cash_change_pct": None,
        "accounts_payable_change_pct": None,
        "debt_change_pct": None,
        "negative_operating_cash_flow_streak": 0,
    }

    if len(monthly_history) >= 6:
        prior_revenue = sum(
            (_decimal(month.get("revenue")) for month in monthly_history[-6:-3]), ZERO
        )
        recent_revenue = sum(
            (_decimal(month.get("revenue")) for month in monthly_history[-3:]), ZERO
        )
        revenue_change = _relative_change(recent_revenue, prior_revenue)
        if revenue_change is not None:
            trends["revenue_change_pct"] = _round_money(revenue_change * ONE_HUNDRED)
            if revenue_change <= Decimal("-0.05"):
                severity = "high" if revenue_change <= Decimal("-0.15") else "medium"
                signals.append(
                    {
                        # Same category as the monthly sales-growth check, so falling sales count once.
                        "category": "Sales risk",
                        "severity": severity,
                        "metric": "revenue_change_pct",
                        "value": trends["revenue_change_pct"],
                        "threshold": Decimal("-5.00"),
                        "detected_pattern": "Revenue declined across the latest three months",
                        "supporting_indicator": "Three-month revenue trend",
                        "explanation": (
                            f"Revenue for the latest three months changed by "
                            f"{trends['revenue_change_pct']}% compared with the prior three months."
                        ),
                    }
                )

    if len(monthly_history) >= 4:
        start = monthly_history[-4]
        end = monthly_history[-1]
        for field, key, label, medium_threshold, high_threshold in (
            ("cash", "cash_change_pct", "Cash balance", Decimal("-0.05"), Decimal("-0.15")),
            (
                "accounts_payable",
                "accounts_payable_change_pct",
                "Accounts payable",
                Decimal("0.10"),
                Decimal("0.20"),
            ),
            ("debt", "debt_change_pct", "Debt", Decimal("0.10"), Decimal("0.20")),
        ):
            change = _relative_change(_decimal(end.get(field)), _decimal(start.get(field)))
            if change is None:
                continue
            trends[key] = _round_money(change * ONE_HUNDRED)
            is_adverse = change <= medium_threshold if field == "cash" else change >= medium_threshold
            if is_adverse:
                is_high = change <= high_threshold if field == "cash" else change >= high_threshold
                signals.append(
                    {
                        "category": (
                            "Liquidity risk" if field == "cash"
                            else "Working-capital risk" if field == "accounts_payable"
                            else "Debt risk"
                        ),
                        "severity": "high" if is_high else "medium",
                        "metric": key,
                        "value": trends[key],
                        "threshold": _round_money(medium_threshold * ONE_HUNDRED),
                        "detected_pattern": f"{label} {'declined' if field == 'cash' else 'increased'} over three months",
                        "supporting_indicator": "Three-month balance trend",
                        "explanation": (
                            f"{label} changed by {trends[key]}% over the latest three-month interval."
                        ),
                    }
                )

    streak = 0
    for month in reversed(monthly_history):
        if _decimal(month.get("operating_cash_flow")) >= ZERO:
            break
        streak += 1
    trends["negative_operating_cash_flow_streak"] = streak
    if streak >= 2:
        signals.append(
            {
                "category": "Cash-flow risk",
                "severity": "high" if streak >= 3 else "medium",
                "metric": "negative_operating_cash_flow_streak",
                "value": streak,
                "threshold": 2,
                "detected_pattern": (
                    f"Operating cash flow was negative for {streak} consecutive months"
                ),
                "supporting_indicator": "Monthly operating cash flow persistence",
                "explanation": (
                    "Repeated negative operating cash flow is a more persistent warning "
                    "than a single negative period."
                ),
            }
        )

    return signals, trends


def build_financial_metrics(db, business_id) -> dict[str, Decimal | None]:
    balances = ensure_balances(db, business_id)
    income_statement = build_income_statement(db, business_id)
    balance_sheet = build_balance_sheet(db, business_id)
    cash_flow_statement = build_cash_flow_statement(db, business_id)

    revenue = _decimal(income_statement["revenue"])
    gross_profit = _decimal(income_statement["gross_profit"])
    net_income = _decimal(income_statement["net_income"])
    assets_total = _decimal(balance_sheet["assets_total"])
    liabilities_total = _decimal(balance_sheet["liabilities_total"])
    equity_total = _decimal(balance_sheet["equity_total"])

    current_assets = (
        _fetch_account_balance(balances, AccountName.CASH.value)
        + _fetch_account_balance(balances, AccountName.BANK.value)
        + _fetch_account_balance(balances, AccountName.MOBILE_WALLET.value)
        + _fetch_account_balance(balances, AccountName.ACCOUNTS_RECEIVABLE.value)
        + _fetch_account_balance(balances, AccountName.INVENTORY.value)
        + _fetch_account_balance(balances, AccountName.PREPAID_EXPENSES.value)
    )
    current_liabilities = sum(
        (_fetch_account_balance(balances, account.value) for account in CURRENT_LIABILITY_ACCOUNTS),
        ZERO,
    )
    debt_total = sum(
        (_fetch_account_balance(balances, account.value) for account in DEBT_ACCOUNTS),
        ZERO,
    )
    operating_cash_flow = _decimal(cash_flow_statement["operating_activities"]["net"])

    gross_profit_margin = _safe_percent(gross_profit, revenue)
    net_profit_margin = _safe_percent(net_income, revenue)
    working_capital = current_assets - current_liabilities
    current_ratio = (
        None
        if current_liabilities == ZERO
        else _round_money(current_assets / current_liabilities)
    )
    debt_to_equity_ratio = ZERO if equity_total == ZERO else _round_money(debt_total / equity_total)
    debt_to_asset_ratio = ZERO if assets_total == ZERO else _round_money(debt_total / assets_total)

    return {
        "revenue": _round_money(revenue),
        "gross_profit": _round_money(gross_profit),
        "net_income": _round_money(net_income),
        "gross_profit_margin": gross_profit_margin,
        "net_profit_margin": net_profit_margin,
        "current_assets": _round_money(current_assets),
        "current_liabilities": _round_money(current_liabilities),
        "working_capital": _round_money(working_capital),
        "current_ratio": current_ratio,
        "debt_to_equity_ratio": debt_to_equity_ratio,
        "debt_to_asset_ratio": debt_to_asset_ratio,
        "operating_cash_flow": _round_money(operating_cash_flow),
    }


def build_loan_readiness_profile(
    db, business_id, ratio_framework=None, metrics=None, monthly_history=None
) -> dict:
    metrics = metrics or build_financial_metrics(db, business_id)
    ratio_framework = ratio_framework or build_ratio_framework(db, business_id)
    score = 100
    key_factors = []

    for ratio in ratio_framework["ratios"]:
        if ratio["status"] == "red":
            score -= 12
            key_factors.append(f"{ratio['label']} is below its action threshold")
        elif ratio["status"] == "yellow":
            score -= 6
            key_factors.append(f"{ratio['label']} needs monitoring")
    if metrics["operating_cash_flow"] < ZERO:
        score -= 25
        key_factors.append("Negative operating cash flow")
    if metrics["working_capital"] < ZERO:
        score -= 15
        key_factors.append("Working capital below zero")

    score = max(0, min(100, score))

    if score >= 70:
        readiness_level = "High"
        summary = "The recorded financial indicators currently suggest stronger financing readiness. A lender must independently assess the business."
    elif score >= 45:
        readiness_level = "Moderate"
        summary = "The recorded financial indicators suggest areas to strengthen before seeking financing. A lender must independently assess the business."
    else:
        readiness_level = "Low"
        summary = "The recorded financial indicators suggest several areas to strengthen. This profile is not a lending decision."

    history = monthly_history if monthly_history is not None else get_monthly_history(db, business_id)
    recent_months = history[-6:]
    monthly_cash_generation = None
    if len(recent_months) >= 3:
        monthly_cash_generation = _round_money(
            sum(
                (_decimal(month.get("operating_cash_flow")) for month in recent_months),
                ZERO,
            )
            / Decimal(len(recent_months))
        )

    return {
        "score": score,
        "readiness_level": readiness_level,
        "summary": summary,
        "key_factors": key_factors,
        "repayment_capacity": {
            "monthly_cash_generation": monthly_cash_generation,
            "months_used": len(recent_months),
        },
        "metrics_snapshot": {
            "gross_profit_margin": metrics["gross_profit_margin"],
            "net_profit_margin": metrics["net_profit_margin"],
            "current_ratio": metrics["current_ratio"],
            "debt_to_equity_ratio": metrics["debt_to_equity_ratio"],
            "working_capital": metrics["working_capital"],
            "operating_cash_flow": metrics["operating_cash_flow"],
        },
        "ratio_stage": ratio_framework["stage"],
    }


def build_risk_analysis(db, business_id) -> dict:
    metrics = build_financial_metrics(db, business_id)
    ratio_framework = build_ratio_framework(db, business_id)
    monthly_history = get_monthly_history(db, business_id)
    loan_readiness = build_loan_readiness_profile(
        db,
        business_id,
        ratio_framework,
        metrics=metrics,
        monthly_history=monthly_history,
    )
    signals = list(ratio_framework["signals"])

    if metrics["operating_cash_flow"] < ZERO:
        cash_flow_severity_threshold = -metrics["revenue"] * Decimal("0.05")
        signals.append(
            {
                "category": "Cash-flow risk",
                "severity": (
                    "high"
                    if metrics["operating_cash_flow"] < cash_flow_severity_threshold
                    else "medium"
                ),
                "metric": "operating_cash_flow",
                "value": metrics["operating_cash_flow"],
                "threshold": Decimal("0.00"),
                "severity_threshold": cash_flow_severity_threshold,
                "detected_pattern": "Operating cash flow is negative",
                "supporting_indicator": "High severity below -5% of revenue",
                "explanation": (
                    "Operating cash flow is below zero, which may reduce the business's "
                    "short-term flexibility. Severity is high when the deficit exceeds "
                    "5% of revenue."
                ),
            }
        )

    if metrics["working_capital"] < ZERO:
        signals.append(
            {
                "category": "Working-capital risk",
                "severity": "high" if metrics["working_capital"] < Decimal("-100") else "medium",
                "metric": "working_capital",
                "value": metrics["working_capital"],
                "threshold": Decimal("0.00"),
                "detected_pattern": "Working capital is negative",
                "supporting_indicator": "Working capital",
                "explanation": "The business has insufficient short-term resources to support operations.",
            }
        )

    trend_signals, trends = _trend_signals(monthly_history)
    signals.extend(trend_signals)
    signals.extend(build_trigger_signals(db, business_id, ratio_framework))

    debt_assessment = build_debt_assessment(db, business_id)
    debt_status = debt_assessment["over_indebtedness"]
    if debt_status["status"] in ("over_indebted", "approaching"):
        signals.append(
            {
                "category": "Debt risk",
                "severity": "high" if debt_status["status"] == "over_indebted" else "medium",
                "metric": "over_indebtedness",
                "value": len(debt_status["reasons"]),
                "threshold": 1,
                "detected_pattern": debt_status["label"],
                "supporting_indicator": "; ".join(debt_status["reasons"]),
                "explanation": "Debt is checked against the ratio sheet's debt limits and whether assets still cover all debts.",
                "suggested_action": "Avoid new borrowing, retain earnings and reduce drawings until the debt tests are back within range.",
            }
        )

    # Count the strongest signal per category so overlapping checks do not
    # inflate the overall score merely by measuring the same risk twice.
    severity_points = {"low": 1, "medium": 2, "high": 3}
    points_by_category = {}
    for signal in signals:
        category = signal["category"]
        if category == "Record check":  # a data-entry prompt, not a financial risk
            continue
        points_by_category[category] = max(
            points_by_category.get(category, 0),
            severity_points[signal["severity"]],
        )
    risk_points = sum(points_by_category.values())
    overall_risk_score = min(100, risk_points * 10)

    if risk_points >= 6:
        overall_health = "At Risk"
    elif risk_points >= 2:
        overall_health = "Needs Attention"
    else:
        overall_health = "Healthy"

    return {
        "metrics": metrics,
        "monthly_history": monthly_history[-12:],
        "ratio_framework": ratio_framework,
        "signals": signals,
        "overall_health": overall_health,
        "overall_risk_score": overall_risk_score,
        "risk_aggregation": {
            "method": "severity-weighted distinct risk categories",
            "points": risk_points,
            "category_points": points_by_category,
            "thresholds": {"needs_attention": 2, "at_risk": 6},
        },
        "trends": trends,
        "risk_count": len(signals),
        "loan_readiness": loan_readiness,
        "debt_assessment": debt_assessment,
    }


def build_loan_scenario(
    db,
    business_id,
    proposed_amount: Decimal,
    proposed_monthly_payment: Decimal,
) -> dict:
    """Assess a proposed payment against recent OCF, without implying approval."""
    history = get_monthly_history(db, business_id)
    if len(history) < 3:
        return {
            "available": False,
            "status": "insufficient_history",
            "months_available": len(history),
            "required_months": 3,
            "message": "At least three completed months are needed for a repayment scenario.",
        }

    recent_months = history[-6:]
    monthly_operating_cash_flow = sum(
        (_decimal(month.get("operating_cash_flow")) for month in recent_months), ZERO
    ) / Decimal(len(recent_months))
    remaining_cash_flow = monthly_operating_cash_flow - proposed_monthly_payment
    coverage_ratio = (
        _round_money(monthly_operating_cash_flow / proposed_monthly_payment)
        if proposed_monthly_payment > ZERO
        else None
    )

    if monthly_operating_cash_flow <= ZERO or remaining_cash_flow < ZERO:
        assessment = "Strained"
    elif coverage_ratio is not None and coverage_ratio < Decimal("1.5"):
        assessment = "Caution"
    else:
        assessment = "Within observed cash flow"
    debt_after_loan = project_new_loan(
        build_debt_assessment(db, business_id), proposed_amount, proposed_monthly_payment
    )

    return {
        "debt_after_loan": debt_after_loan,
        "available": True,
        "status": "scenario_estimate",
        "proposed_amount": _round_money(proposed_amount),
        "proposed_monthly_payment": _round_money(proposed_monthly_payment),
        "monthly_operating_cash_flow": _round_money(monthly_operating_cash_flow),
        "remaining_monthly_cash_flow": _round_money(remaining_cash_flow),
        "payment_coverage_ratio": coverage_ratio,
        "assessment": assessment,
        "months_used": len(recent_months),
        "message": (
            "Illustrative comparison against recent operating cash flow only. "
            "Existing scheduled debt payments, interest-rate terms, fees, seasonality, "
            "and lender criteria are not fully represented; this is not a lending decision."
        ),
    }
