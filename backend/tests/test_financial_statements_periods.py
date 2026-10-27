from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.business_routes import update_business_financial_settings
from app.api.financial_statements_routes import get_financial_statements
from app.database import Base
from app.tables.account_balance import AccountName
from app.tables.business import Business
from app.schemas.business import BusinessFinancialSettingsUpdate
from app.services.financial_statements import build_template_statements
from app.services.journal import record_journal_entry
from fastapi import HTTPException


def test_comparative_statements_reconcile_from_journal_activity():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Statement test shop",
        owner_name="Test owner",
        contact="statements@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()

    try:
        record_journal_entry(
            db,
            business.id,
            date(2024, 12, 31),
            [
                (AccountName.CASH, Decimal("1000.00")),
                (AccountName.INVENTORY, Decimal("200.00")),
                (AccountName.OWNER_CAPITAL, Decimal("1200.00")),
            ],
            source_type="opening_position",
        )
        record_journal_entry(
            db,
            business.id,
            date(2025, 1, 8),
            [
                (AccountName.CASH, Decimal("500.00")),
                (AccountName.REVENUE, Decimal("500.00")),
                (AccountName.COGS, Decimal("100.00")),
                (AccountName.INVENTORY, Decimal("-100.00")),
            ],
        )
        record_journal_entry(
            db,
            business.id,
            date(2025, 1, 15),
            [
                (AccountName.RENT_EXPENSE, Decimal("50.00")),
                (AccountName.CASH, Decimal("-50.00")),
            ],
        )
        record_journal_entry(
            db,
            business.id,
            date(2025, 2, 1),
            [
                (AccountName.CASH, Decimal("75.00")),
                (AccountName.REVENUE, Decimal("75.00")),
            ],
        )
        db.commit()

        statements = build_template_statements(
            db,
            business.id,
            date(2025, 1, 1),
            date(2025, 1, 31),
            date(2024, 12, 1),
            date(2024, 12, 31),
        )

        current_income = statements["income_statement"]["current"]
        prior_income = statements["income_statement"]["prior"]
        current_balance = statements["balance_sheet"]["current"]
        prior_balance = statements["balance_sheet"]["prior"]
        cash_flow = statements["cash_flow_statement"]

        assert current_income["revenue"] == Decimal("500.00")
        assert current_income["cost_of_goods_sold"] == Decimal("100.00")
        assert current_income["operating_expenses"] == Decimal("50.00")
        assert current_income["net_income"] == Decimal("350.00")
        assert prior_income["revenue"] == Decimal("0")

        assert current_balance["assets_total"] == Decimal("1550.00")
        assert current_balance["equity_total"] == Decimal("1550.00")
        assert current_balance["balance_check"] == Decimal("0.00")
        assert prior_balance["assets_total"] == Decimal("1200.00")
        assert prior_balance["balance_check"] == Decimal("0.00")

        assert cash_flow["cash_at_start"] == Decimal("1000.00")
        assert cash_flow["cash_at_end"] == Decimal("1450.00")
        assert cash_flow["net_cash_change"] == Decimal("450.00")
        assert cash_flow["cash_check"] == Decimal("0.00")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_statement_endpoint_period_validation_and_currency_setting():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Settings test shop",
        owner_name="Test owner",
        contact="settings@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()

    try:
        update_business_financial_settings(
            BusinessFinancialSettingsUpdate(currency="EUR"),
            business,
            db,
        )
        result = get_financial_statements(
            business.id,
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 31),
            prior_start_date=date(2024, 12, 1),
            prior_end_date=date(2024, 12, 31),
            db=db,
            _business=business,
        )
        assert result["business"]["currency"] == "EUR"
        assert result["balance_sheet"]["current"]["balance_check"] == Decimal("0.00")
        assert result["cash_flow_statement"]["cash_check"] == Decimal("0.00")

        try:
            get_financial_statements(
                business.id,
                start_date=date(2025, 1, 1),
                end_date=date(2025, 1, 31),
                prior_start_date=date(2024, 11, 30),
                prior_end_date=date(2024, 12, 31),
                db=db,
                _business=business,
            )
        except HTTPException as exc:
            assert exc.status_code == 422
            assert "same number of days" in exc.detail
        else:
            raise AssertionError("Unequal-length statement periods were accepted")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _statement_business():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    business = Business(
        business_name="Opening in period",
        owner_name="Test owner",
        contact="opening@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    return db, business


def test_cash_flow_treats_opening_balances_inside_the_period_as_the_starting_point():
    db, business = _statement_business()
    try:
        record_journal_entry(
            db,
            business.id,
            date(2026, 3, 1),
            [
                (AccountName.CASH, Decimal("1000.00")),
                (AccountName.INVENTORY, Decimal("300.00")),
                (AccountName.OWNER_CAPITAL, Decimal("800.00")),
                (AccountName.RETAINED_EARNINGS, Decimal("500.00")),
            ],
            source_type="opening_position",
        )
        record_journal_entry(
            db,
            business.id,
            date(2026, 3, 10),
            [(AccountName.CASH, Decimal("200.00")), (AccountName.REVENUE, Decimal("200.00"))],
        )
        db.commit()

        flow = build_template_statements(
            db, business.id, date(2026, 1, 1), date(2026, 12, 31), date(2025, 1, 1), date(2025, 12, 31)
        )["cash_flow_statement"]

        assert flow["cash_at_start"] == Decimal("1000.00")
        assert flow["cash_at_end"] == Decimal("1200.00")
        assert flow["net_cash_change"] == Decimal("200.00")
        assert flow["cash_check"] == Decimal("0.00")
        # Opening stock and capital are not activity in the period.
        assert flow["operating_activities"]["inventory_change"] == Decimal("0")
        assert flow["financing_activities"]["owners_capital_contributed"] == Decimal("0")
    finally:
        db.close()
