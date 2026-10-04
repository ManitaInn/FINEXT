from decimal import Decimal, ROUND_HALF_UP

from app.models.account_balance import AccountName
from app.services.accounting import ensure_balances
from app.services.ai_risk_model import predict_financial_health
from app.services.financial_statements import (
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
)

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


def build_financial_metrics(db, business_id) -> dict[str, Decimal]:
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
    )
    current_liabilities = (
        _fetch_account_balance(balances, AccountName.ACCOUNTS_PAYABLE.value)
        + _fetch_account_balance(balances, AccountName.LOANS.value)
    )
    debt_total = liabilities_total
    operating_cash_flow = _decimal(cash_flow_statement["operating_activities"]["net"])

    gross_profit_margin = _safe_percent(gross_profit, revenue)
    net_profit_margin = _safe_percent(net_income, revenue)
    working_capital = current_assets - current_liabilities
    current_ratio = ZERO if current_liabilities == ZERO else _round_money(current_assets / current_liabilities)
    debt_to_equity_ratio = ZERO if equity_total == ZERO else _round_money(debt_total / equity_total)
    debt_to_asset_ratio = ZERO if assets_total == ZERO else _round_money(debt_total / assets_total)

    return {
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


def build_loan_readiness_profile(db, business_id) -> dict:
    metrics = build_financial_metrics(db, business_id)
    score = 100
    key_factors = []

    if metrics["gross_profit_margin"] < Decimal("20"):
        score -= 10
        key_factors.append("Gross profit margin below 20%")
    if metrics["net_profit_margin"] < Decimal("10"):
        score -= 25
        key_factors.append("Net profit margin below 10%")
    if metrics["current_ratio"] < Decimal("1.2"):
        score -= 20
        key_factors.append("Current ratio below 1.2")
    if metrics["operating_cash_flow"] < ZERO:
        score -= 25
        key_factors.append("Negative operating cash flow")
    if metrics["debt_to_equity_ratio"] > Decimal("1.5"):
        score -= 20
        key_factors.append("Debt-to-equity ratio above 1.5x")
    if metrics["working_capital"] < ZERO:
        score -= 15
        key_factors.append("Working capital below zero")
    if metrics["debt_to_asset_ratio"] > Decimal("0.4"):
        score -= 10
        key_factors.append("Debt burden above 40% of assets")

    score = max(0, min(100, score))

    if score >= 70:
        status = "Eligible"
        decision = "Approved"
        summary = "The business meets a conservative lender-style readiness standard with acceptable debt pressure and cash generation."
    elif score >= 45:
        status = "Borderline"
        decision = "Review"
        summary = "The business is only moderately ready for borrowing and would likely need tighter covenants or additional support."
    else:
        status = "Not Ready"
        decision = "Declined"
        summary = "The business is not currently aligned with a lender-style borrowing threshold because of weak profitability, liquidity, or debt pressure."

    debt_service_coverage_ratio = ZERO
    if metrics["operating_cash_flow"] > ZERO and metrics["current_liabilities"] > ZERO:
        debt_service_coverage_ratio = _round_money(
            metrics["operating_cash_flow"] / max(metrics["current_liabilities"] * Decimal("0.35"), Decimal("1"))
        )

    if debt_service_coverage_ratio >= Decimal("1.5"):
        capacity_status = "Strong"
    elif debt_service_coverage_ratio >= Decimal("1.0"):
        capacity_status = "Moderate"
    else:
        capacity_status = "Weak"

    monthly_cash_generation = max(ZERO, metrics["operating_cash_flow"] / Decimal("12"))
    recommended_limit = max(ZERO, monthly_cash_generation * Decimal("6"))

    return {
        "score": score,
        "status": status,
        "decision": decision,
        "summary": summary,
        "key_factors": key_factors,
        "repayment_capacity": {
            "debt_service_coverage_ratio": debt_service_coverage_ratio,
            "monthly_cash_generation": _round_money(monthly_cash_generation),
            "recommended_limit": _round_money(recommended_limit),
            "capacity_status": capacity_status,
        },
        "metrics_snapshot": {
            "gross_profit_margin": metrics["gross_profit_margin"],
            "net_profit_margin": metrics["net_profit_margin"],
            "current_ratio": metrics["current_ratio"],
            "debt_to_equity_ratio": metrics["debt_to_equity_ratio"],
            "working_capital": metrics["working_capital"],
            "operating_cash_flow": metrics["operating_cash_flow"],
        },
    }


def build_risk_analysis(db, business_id) -> dict:
    metrics = build_financial_metrics(db, business_id)
    loan_readiness = build_loan_readiness_profile(db, business_id)
    signals = []

    if metrics["net_profit_margin"] < Decimal("5"):
        signals.append(
            {
                "category": "Profitability risk",
                "severity": "high" if metrics["net_profit_margin"] < ZERO else "medium",
                "metric": "net_profit_margin",
                "value": metrics["net_profit_margin"],
                "threshold": Decimal("5.00"),
                "detected_pattern": "Net profit margin below 5%",
                "supporting_indicator": "Profitability",
                "explanation": "The business is generating a weak profit margin relative to revenue.",
            }
        )

    if metrics["current_ratio"] < Decimal("1.0"):
        signals.append(
            {
                "category": "Liquidity risk",
                "severity": "high" if metrics["current_ratio"] < Decimal("1.0") else "medium",
                "metric": "current_ratio",
                "value": metrics["current_ratio"],
                "threshold": Decimal("1.00"),
                "detected_pattern": "Current ratio below 1.0",
                "supporting_indicator": "Liquidity",
                "explanation": "Current assets do not fully cover current liabilities.",
            }
        )

    if metrics["operating_cash_flow"] < ZERO:
        signals.append(
            {
                "category": "Cash-flow risk",
                "severity": "high" if metrics["operating_cash_flow"] < Decimal("-100") else "medium",
                "metric": "operating_cash_flow",
                "value": metrics["operating_cash_flow"],
                "threshold": Decimal("0.00"),
                "detected_pattern": "Operating cash flow is negative",
                "supporting_indicator": "Cash flow",
                "explanation": "Operating cash flow is below zero, which may reduce the business's short-term flexibility.",
            }
        )

    if metrics["debt_to_equity_ratio"] > Decimal("2.0"):
        signals.append(
            {
                "category": "Debt risk",
                "severity": "high" if metrics["debt_to_equity_ratio"] > Decimal("3.0") else "medium",
                "metric": "debt_to_equity_ratio",
                "value": metrics["debt_to_equity_ratio"],
                "threshold": Decimal("2.00"),
                "detected_pattern": "Debt-to-equity ratio exceeds 2.0",
                "supporting_indicator": "Debt",
                "explanation": "The business is carrying a high debt load relative to its equity.",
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

    if not signals:
        overall_health = "Healthy"
    elif len(signals) == 1:
        overall_health = "Needs Attention"
    else:
        overall_health = "At Risk"

    ai_prediction = predict_financial_health(metrics)

    return {
        "metrics": metrics,
        "signals": signals,
        "overall_health": overall_health,
        "risk_count": len(signals),
        "ai_prediction": ai_prediction,
        "loan_readiness": loan_readiness,
    }
