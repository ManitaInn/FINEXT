import uuid
from decimal import Decimal as D

import pytest

from app.services.risk_analysis import build_risk_analysis


@pytest.fixture(autouse=True)
def _no_trigger_signals(monkeypatch):
    # AI trigger rules read the ledger; these tests stub every other data source.
    monkeypatch.setattr(
        "app.services.risk_analysis.build_trigger_signals",
        lambda db, business_id, ratio_framework=None: [],
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_debt_assessment",
        lambda db, business_id: {"over_indebtedness": {"status": "no_debt", "reasons": []}},
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.project_new_loan",
        lambda assessment, amount, payment: {"verdict": "stubbed"},
    )


def test_risk_analysis_flags_multiple_risk_signals(monkeypatch):
    monkeypatch.setattr(
        "app.services.risk_analysis.build_income_statement",
        lambda db, business_id: {
            "revenue": D("1000.00"),
            "cost_of_goods_sold": D("600.00"),
            "gross_profit": D("400.00"),
            "operating_expenses": D("300.00"),
            "interest_expense": D("80.00"),
            "net_income": D("20.00"),
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_balance_sheet",
        lambda db, business_id: {
            "assets_total": D("2200.00"),
            "liabilities_total": D("1800.00"),
            "equity_total": D("400.00"),
            "balance_check": True,
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_cash_flow_statement",
        lambda db, business_id: {
            "operating_activities": {"net": D("-250.00")},
            "investing_activities": {"net": D("-50.00")},
            "financing_activities": {"net": D("100.00")},
            "net_cash_change": D("-200.00"),
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.ensure_balances",
        lambda db, business_id: {
            "cash": type("Row", (), {"balance": D("300.00")})(),
            "bank": type("Row", (), {"balance": D("200.00")})(),
            "mobile_wallet": type("Row", (), {"balance": D("100.00")})(),
            "accounts_receivable": type("Row", (), {"balance": D("600.00")})(),
            "inventory": type("Row", (), {"balance": D("400.00")})(),
            "accounts_payable": type("Row", (), {"balance": D("1500.00")})(),
            "loans": type("Row", (), {"balance": D("300.00")})(),
            "owner_capital": type("Row", (), {"balance": D("1000.00")})(),
        },
    )

    monkeypatch.setattr(
        "app.services.risk_analysis.get_monthly_history",
        lambda db, business_id: [],
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_ratio_framework",
        lambda db, business_id: {
            "stage": "external_benchmark",
            "completed_months": 0,
            "ratios": [],
            "signals": [
                {"category": "Profitability risk", "severity": "medium"},
                {"category": "Liquidity risk", "severity": "high"},
                {"category": "Debt risk", "severity": "high"},
            ],
        },
    )

    result = build_risk_analysis(None, uuid.uuid4())

    assert "ai_prediction" not in result
    assert "prevention_plan" not in result
    assert result["metrics"]["gross_profit_margin"] == D("40.00")
    assert result["metrics"]["net_profit_margin"] == D("2.00")
    # Unclassified "loans" carry code 2600 (long-term), so only payables are current.
    assert result["metrics"]["current_ratio"] == D("1.07")
    assert result["metrics"]["debt_to_equity_ratio"] == D("0.75")
    assert result["overall_health"] == "At Risk"
    assert any(signal["category"] == "Profitability risk" for signal in result["signals"])
    assert any(signal["category"] == "Cash-flow risk" for signal in result["signals"])
    assert any(signal["category"] == "Liquidity risk" for signal in result["signals"])
    assert any(signal["category"] == "Debt risk" for signal in result["signals"])
    assert "loan_readiness" in result
    assert result["loan_readiness"]["readiness_level"] in {"High", "Moderate", "Low"}
    assert "decision" not in result["loan_readiness"]
    assert "repayment_capacity" in result["loan_readiness"]
    assert 0 <= result["loan_readiness"]["score"] <= 100


def test_no_current_liabilities_has_no_current_ratio_penalty(monkeypatch):
    monkeypatch.setattr(
        "app.services.risk_analysis.build_income_statement",
        lambda db, business_id: {
            "revenue": D("1000"),
            "gross_profit": D("400"),
            "net_income": D("200"),
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_balance_sheet",
        lambda db, business_id: {
            "assets_total": D("1000"),
            "liabilities_total": D("0"),
            "equity_total": D("1000"),
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_cash_flow_statement",
        lambda db, business_id: {"operating_activities": {"net": D("200")}},
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.ensure_balances",
        lambda db, business_id: {
            name: type("Row", (), {"balance": D("0")})()
            for name in (
                "cash", "bank", "mobile_wallet", "accounts_receivable",
                "inventory", "accounts_payable", "loans",
            )
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis._fetch_account_balance",
        lambda balances, account_name: D("1000") if account_name == "cash" else D("0"),
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.get_monthly_history",
        lambda db, business_id: [],
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_ratio_framework",
        lambda db, business_id: {
            "stage": "external_benchmark",
            "completed_months": 0,
            "ratios": [],
            "signals": [],
        },
    )

    from app.services.risk_analysis import build_financial_metrics, build_loan_readiness_profile

    metrics = build_financial_metrics(None, uuid.uuid4())
    readiness = build_loan_readiness_profile(None, uuid.uuid4())

    assert metrics["current_ratio"] is None
    assert readiness["readiness_level"] == "High"
    assert "Current ratio below 1.2" not in readiness["key_factors"]


@pytest.mark.parametrize(
    ("revenue", "expected_severity"),
    [(D("1000"), "high"), (D("10000"), "medium")],
)
def test_negative_cash_flow_severity_scales_with_revenue(
    monkeypatch, revenue, expected_severity
):
    from app.services.risk_analysis import build_risk_analysis

    monkeypatch.setattr(
        "app.services.risk_analysis.build_financial_metrics",
        lambda db, business_id: {
            "revenue": revenue,
            "gross_profit": D("500"),
            "net_income": D("100"),
            "gross_profit_margin": D("50"),
            "net_profit_margin": D("10"),
            "current_assets": D("1000"),
            "current_liabilities": D("500"),
            "working_capital": D("500"),
            "current_ratio": D("2"),
            "debt_to_equity_ratio": D("0.5"),
            "debt_to_asset_ratio": D("0.2"),
            "operating_cash_flow": D("-60"),
        },
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_loan_readiness_profile",
        lambda db, business_id, ratio_framework=None, **_: {},
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.get_monthly_history",
        lambda db, business_id: [],
    )
    monkeypatch.setattr(
        "app.services.risk_analysis.build_ratio_framework",
        lambda db, business_id: {
            "stage": "external_benchmark",
            "completed_months": 0,
            "ratios": [],
            "signals": [],
        },
    )
    result = build_risk_analysis(None, uuid.uuid4())
    cash_flow_signal = next(
        signal for signal in result["signals"] if signal["category"] == "Cash-flow risk"
    )

    assert cash_flow_signal["severity"] == expected_severity
    assert cash_flow_signal["severity_threshold"] == -revenue * D("0.05")


def test_trend_signals_capture_persistence_and_severity_weighted_aggregation(monkeypatch):
    from app.services.risk_analysis import _trend_signals

    history = [
        {
            "revenue": 1000 - (i * 100),
            "cash": 1000 - (i * 100),
            "accounts_payable": 500 + (i * 100),
            "debt": 1000 + (i * 100),
            "operating_cash_flow": -100,
        }
        for i in range(6)
    ]
    signals, trends = _trend_signals(history)

    assert trends["negative_operating_cash_flow_streak"] == 6
    assert trends["revenue_change_pct"] == D("-33.33")
    assert {signal["category"] for signal in signals} >= {
        "Profitability risk",
        "Liquidity risk",
        "Working-capital risk",
        "Debt risk",
        "Cash-flow risk",
    }
    assert next(
        signal for signal in signals if signal["metric"] == "negative_operating_cash_flow_streak"
    )["severity"] == "high"


def test_loan_scenario_compares_proposed_payment_with_recent_operating_cash_flow(monkeypatch):
    from app.services.risk_analysis import build_loan_scenario

    monkeypatch.setattr(
        "app.services.risk_analysis.get_monthly_history",
        lambda db, business_id: [
            {"operating_cash_flow": value}
            for value in (1200, 1400, 1000, 900, 1100, 1200)
        ],
    )

    result = build_loan_scenario(None, uuid.uuid4(), D("10000"), D("1200"))

    assert result["available"] is True
    assert result["monthly_operating_cash_flow"] == D("1133.33")
    assert result["remaining_monthly_cash_flow"] == D("-66.67")
    assert result["assessment"] == "Strained"
    assert "not a lending decision" in result["message"]


def test_loan_scenario_requires_three_months_of_history(monkeypatch):
    from app.services.risk_analysis import build_loan_scenario

    monkeypatch.setattr(
        "app.services.risk_analysis.get_monthly_history",
        lambda db, business_id: [{"operating_cash_flow": 1000}] * 2,
    )

    result = build_loan_scenario(None, uuid.uuid4(), D("5000"), D("300"))

    assert result["available"] is False
    assert result["status"] == "insufficient_history"


def test_loan_scenario_request_rejects_zero_or_negative_values():
    from pydantic import ValidationError

    from app.api.risk_analysis_routes import LoanScenarioRequest

    assert LoanScenarioRequest(
        proposed_amount="1000.00",
        proposed_monthly_payment="100.00",
    ).proposed_amount == D("1000.00")
    with pytest.raises(ValidationError):
        LoanScenarioRequest(proposed_amount="0", proposed_monthly_payment="100")
    with pytest.raises(ValidationError):
        LoanScenarioRequest(proposed_amount="1000", proposed_monthly_payment="-1")
