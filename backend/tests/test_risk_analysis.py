import uuid
from decimal import Decimal as D

from app.services.risk_analysis import build_risk_analysis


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

    result = build_risk_analysis(None, uuid.uuid4())

    assert result["metrics"]["gross_profit_margin"] == D("40.00")
    assert result["metrics"]["net_profit_margin"] == D("2.00")
    assert result["metrics"]["current_ratio"] == D("0.89")
    assert result["metrics"]["debt_to_equity_ratio"] == D("4.50")
    assert result["overall_health"] == "At Risk"
    assert any(signal["category"] == "Profitability risk" for signal in result["signals"])
    assert any(signal["category"] == "Cash-flow risk" for signal in result["signals"])
    assert any(signal["category"] == "Liquidity risk" for signal in result["signals"])
    assert any(signal["category"] == "Debt risk" for signal in result["signals"])
    assert "ai_prediction" in result
    assert result["ai_prediction"]["model"] == "xgboost"
    assert result["ai_prediction"]["status"] in {"ready", "fallback"}
    assert "features" in result["ai_prediction"]
    assert "fallback_used" in result["ai_prediction"]
    assert "loan_readiness" in result
    assert result["loan_readiness"]["status"] in {"Eligible", "Borderline", "Not Ready"}
    assert result["loan_readiness"]["decision"] in {"Approved", "Review", "Declined"}
    assert "repayment_capacity" in result["loan_readiness"]
    assert 0 <= result["loan_readiness"]["score"] <= 100
