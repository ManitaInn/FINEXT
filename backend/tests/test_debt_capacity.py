from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.tables.account_balance import AccountName as A
from app.tables.business import Business
from app.tables.loan import LoanRecord
from app.tables.opening_position import OpeningPosition
from app.services.debt_capacity import build_debt_assessment, project_new_loan
from app.services.journal import record_journal_entry

D = Decimal
TODAY = date(2025, 8, 15)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    yield session
    session.close()
    engine.dispose()


def _business(db, opening, monthly, loan_term=12, loan_amount=None):
    business = Business(
        business_name="Debt shop", owner_name="Owner", contact="debt@example.com",
        business_type="retail", location="Test", registration_status="unregistered", years_of_operation=1,
    )
    db.add(business)
    db.flush()
    db.add(OpeningPosition(business_id=business.id, entry_method="historical", as_of_date=date(2025, 4, 30)))
    record_journal_entry(db, business.id, date(2025, 4, 30), opening, source_type="opening_position")
    if loan_amount:
        db.add(
            LoanRecord(
                business_id=business.id, lender="Bank", lender_type="bank_mfi", term_months=loan_term,
                account_name=A.LONG_TERM_LOANS.value, principal=loan_amount, outstanding_balance=loan_amount,
                start_date=date(2025, 4, 30),
            )
        )
    for month in (5, 6, 7):
        record_journal_entry(db, business.id, date(2025, month, 10), monthly)
    db.commit()
    return business


def test_healthy_business_can_borrow_up_to_the_benchmark_limits(db):
    business = _business(
        db,
        [(A.CASH, D("10000")), (A.LONG_TERM_LOANS, D("1200")), (A.OWNER_CAPITAL, D("8800"))],
        [(A.CASH, D("800")), (A.REVENUE, D("1000")), (A.RENT_EXPENSE, D("200"))],
        loan_amount=D("1200"),
    )
    result = build_debt_assessment(db, business.id, today=TODAY)

    assert result["over_indebtedness"]["status"] == "healthy"
    checks = {c["key"]: c for c in result["over_indebtedness"]["checks"]}
    assert checks["debt_to_equity"]["value"] == D("0.11")  # 1,200 / 11,200
    assert checks["debt_service_coverage"]["value"] == D("8.00")  # EBITDA 800 / instalment 100
    assert result["basis"]["monthly_debt_service"] == D("100.00")

    borrowing = result["borrowing"]
    assert borrowing["recommendation"] == "can_borrow"
    # Comfortable: debt-to-asset stays at 40% -> (0.4 x 12,400 - 1,200) / 0.6
    assert borrowing["capacity"]["comfortable"]["additional_debt"] == D("6266.67")
    assert borrowing["capacity"]["comfortable"]["additional_monthly_payment"] == D("433.33")  # 800 / 1.5 - 100
    assert borrowing["capacity"]["maximum"]["additional_debt"] == D("10000.00")  # debt-to-asset stays below 50%
    assert borrowing["capacity"]["maximum"]["additional_monthly_payment"] == D("540.00")  # 800 / 1.25 - 100
    assert borrowing["capacity"]["comfortable"]["by_term"]["12"] == D("5199.96")

    fits = project_new_loan(result, D("9000"), D("400"))
    assert fits["verdict"] == "Fits within the debt limits"
    too_much = project_new_loan(result, D("12000"), D("600"))
    assert too_much["zones"] == {"debt_to_equity": "green", "debt_to_asset": "yellow", "debt_service_coverage": "yellow"}
    assert too_much["verdict"].startswith("Caution")


def test_loss_making_business_with_heavy_debt_is_over_indebted(db):
    business = _business(
        db,
        [(A.CASH, D("6000")), (A.LONG_TERM_LOANS, D("5000")), (A.OWNER_CAPITAL, D("1000"))],
        [(A.CASH, D("-300")), (A.REVENUE, D("300")), (A.RENT_EXPENSE, D("600"))],
    )
    result = build_debt_assessment(db, business.id, today=TODAY)

    assert result["over_indebtedness"]["status"] == "over_indebted"
    checks = {c["key"]: c for c in result["over_indebtedness"]["checks"]}
    assert checks["debt_to_equity"]["status"] == "red"  # 5,000 / 100 equity
    assert result["borrowing"]["recommendation"] == "do_not_borrow"
    assert project_new_loan(result, D("1000"), D("100"))["verdict"] == "Would over-indebt the business"


def test_debts_larger_than_assets_fail_the_solvency_test(db):
    business = _business(
        db,
        [(A.CASH, D("1000")), (A.SHORT_TERM_BORROWINGS, D("1000")), (A.OWNER_CAPITAL, D("0"))],
        [(A.CASH, D("-200")), (A.RENT_EXPENSE, D("200"))],
    )
    result = build_debt_assessment(db, business.id, today=TODAY)
    solvency = next(c for c in result["over_indebtedness"]["checks"] if c["key"] == "solvency")
    assert solvency["status"] == "red"
    assert result["over_indebtedness"]["label"] == "Over-indebted"


def test_too_little_history_gives_no_borrowing_advice(db):
    business = _business(
        db,
        [(A.CASH, D("1000")), (A.OWNER_CAPITAL, D("1000"))],
        [(A.CASH, D("100")), (A.REVENUE, D("100"))],
    )
    result = build_debt_assessment(db, business.id, today=date(2025, 6, 15))
    assert result["over_indebtedness"]["status"] == "no_debt"
    assert result["borrowing"]["recommendation"] == "insufficient_history"
