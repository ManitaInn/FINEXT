from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.tables.account_balance import AccountName
from app.tables.business import Business
from app.tables.journal_entry import JournalEntry
from app.tables.opening_position import OpeningPosition
from app.tables.transaction import Transaction
from app.services.financial_ratios import build_ratio_framework
from app.services.journal import record_journal_entry


def test_ratio_framework_applies_maturity_schedule_and_own_history_stage():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Ratio test shop",
        owner_name="Test owner",
        contact="ratios@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    db.add(
        OpeningPosition(
            business_id=business.id,
            entry_method="historical",
            as_of_date=date(2025, 4, 30),
        )
    )
    record_journal_entry(
        db,
        business.id,
        date(2025, 4, 30),
        [
            (AccountName.CASH, Decimal("10000")),
            (AccountName.INVENTORY, Decimal("1000")),
            (AccountName.LOANS, Decimal("1000")),
            (AccountName.OWNER_CAPITAL, Decimal("10000")),
        ],
        source_type="opening_position",
    )

    try:
        for month in range(5, 12):
            revenue = Decimal("600") if month == 11 else Decimal("1000")
            record_journal_entry(
                db,
                business.id,
                date(2025, month, 10),
                [
                    (AccountName.CASH, revenue),
                    (AccountName.REVENUE, revenue),
                    (AccountName.COGS, Decimal("100")),
                    (AccountName.INVENTORY, Decimal("-100")),
                    (AccountName.INVENTORY, Decimal("100")),
                    (AccountName.CASH, Decimal("-100")),
                    (AccountName.RENT_EXPENSE, Decimal("200")),
                    (AccountName.CASH, Decimal("-200")),
                ],
            )
            if month == 7:
                record_journal_entry(
                    db,
                    business.id,
                    date(2025, month, 20),
                    [
                        (AccountName.LOANS, Decimal("-50")),
                        (AccountName.INTEREST_EXPENSE, Decimal("20")),
                        (AccountName.CASH, Decimal("-70")),
                    ],
                )
                db.add(
                    Transaction(
                        business_id=business.id,
                        transaction_date=date(2025, month, 20),
                        transaction_type="loan_repayment",
                        amount=Decimal("70"),
                        amount_paid=Decimal("70"),
                        interest_amount=Decimal("20"),
                    )
                )
        db.commit()

        framework = build_ratio_framework(db, business.id, today=date(2025, 12, 15))
        ratios = {ratio["key"]: ratio for ratio in framework["ratios"]}

        assert framework["completed_months"] == 7
        assert framework["stage"] == "own_baseline"
        assert framework["comparison_primary"] == "Own history"
        assert ratios["gross_profit_margin"]["available"] is True
        assert ratios["gross_profit_margin"]["status"] == "green"
        assert ratios["revenue_growth"]["value"] == Decimal("-40.00")
        assert ratios["revenue_growth"]["comparison_type"] == "own_baseline"
        assert ratios["revenue_growth"]["status"] == "red"
        assert ratios["debt_to_equity_ratio"]["frequency"] == "Quarterly"
        assert ratios["interest_coverage"]["available"] is True
        assert ratios["dscr"]["available"] is True
        assert ratios["interest_coverage"]["period"] == "2025-07-01"
        assert ratios["dscr"]["period"] == "2025-07-01"
        assert any(signal["metric"] == "revenue_growth" for signal in framework["signals"])
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_ratio_framework_uses_reference_thresholds_during_early_months():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Early ratio shop",
        owner_name="Test owner",
        contact="early-ratios@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    db.add(
        OpeningPosition(
            business_id=business.id,
            entry_method="historical",
            as_of_date=date(2025, 4, 30),
        )
    )
    record_journal_entry(
        db,
        business.id,
        date(2025, 4, 30),
        [
            (AccountName.CASH, Decimal("100")),
            (AccountName.ACCOUNTS_PAYABLE, Decimal("100")),
            (AccountName.OWNER_CAPITAL, Decimal("0")),
        ],
        source_type="opening_position",
    )
    record_journal_entry(
        db,
        business.id,
        date(2025, 5, 10),
        [
            (AccountName.RENT_EXPENSE, Decimal("10")),
            (AccountName.CASH, Decimal("-10")),
        ],
    )

    try:
        framework = build_ratio_framework(db, business.id, today=date(2025, 6, 15))
        ratios = {ratio["key"]: ratio for ratio in framework["ratios"]}
        assert framework["completed_months"] == 1
        assert framework["stage"] == "external_benchmark"
        assert ratios["current_ratio"]["available"] is True
        assert ratios["gross_profit_margin"]["available"] is False
        assert ratios["interest_coverage"]["available"] is False
        assert ratios["debt_to_equity_ratio"]["comparison_type"] == "industry_reference"
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
