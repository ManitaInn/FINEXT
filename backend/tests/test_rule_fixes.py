"""Rules settled in the accounting review: false alarms, starting stock and equipment, loan and debt labels."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.business_routes import save_opening_position, set_opening_equipment_life
from app.api.month_end_routes import close_month, preview_month_end
from app.api.transaction_routes import create_transaction
from app.database import Base
from app.schemas.business import OpeningEquipmentLife, OpeningPositionCreate
from app.schemas.month_end import MonthEndCloseRequest
from app.schemas.transaction import TransactionCreate
from app.services.financial_ratios import DEBT_ACCOUNTS, RATIO_DEFINITIONS, _status
from app.tables.account_balance import AccountBalance, AccountName
from app.tables.business import Business
from app.tables.loan import LoanRecord
from app.tables.opening_position import OpeningPosition


@pytest.fixture
def shop():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    business = Business(
        business_name="Rule fix shop",
        owner_name="Owner",
        contact="rules@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    try:
        yield db, business
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def balances(db, business):
    return {row.account: row.balance for row in db.query(AccountBalance).filter_by(business_id=business.id)}


def test_a_healthy_ratio_that_fell_below_its_own_average_is_watch_not_act():
    current_ratio = next(item for item in RATIO_DEFINITIONS if item["key"] == "current_ratio")
    # 12.9x is far above the 1.5x guide, even though it fell more than 20% below its 18.67x average.
    assert _status(current_ratio, Decimal("12.90"), Decimal("18.67"), True) == "yellow"
    # A value that is weak by the guide as well still needs action.
    assert _status(current_ratio, Decimal("1.10"), Decimal("1.60"), True) == "red"


def test_leases_count_as_debt():
    assert AccountName.LEASE_OBLIGATIONS in DEBT_ACCOUNTS


def test_starting_equipment_is_depreciated_once_its_lifespan_is_known(shop):
    db, business = shop
    save_opening_position(
        db, business.id,
        OpeningPositionCreate(entry_method="historical", as_of_date=date(2026, 6, 30), cash="500", fixed_assets="1500", accumulated_depreciation="300"),
    )
    db.commit()

    july = MonthEndCloseRequest(period=date(2026, 7, 1))
    assert preview_month_end(business.id, july, db, business)["opening_equipment_needs_life"] == {"net_value": Decimal("1200.00")}

    set_opening_equipment_life(OpeningEquipmentLife(useful_life_years=5), business, db)
    preview = preview_month_end(business.id, july, db, business)
    assert preview["opening_equipment_needs_life"] is None
    assert preview["depreciation"] == [{"asset_id": None, "asset_name": "Starting equipment", "months": 1, "amount": Decimal("20.00")}]

    close_month(business.id, july, db, business)
    position = db.query(OpeningPosition).filter_by(business_id=business.id).one()
    assert position.opening_equipment_months_depreciated == 1
    assert balances(db, business)["accumulated_depreciation"] == Decimal("320.00")


def test_family_loan_due_within_a_year_moves_to_other_short_term_borrowings(shop):
    db, business = shop
    save_opening_position(db, business.id, OpeningPositionCreate(entry_method="start_fresh", as_of_date=date(2026, 6, 30), cash="500"))
    db.commit()
    create_transaction(business.id, TransactionCreate(
        transaction_date=date(2026, 7, 1), transaction_type="loan_received", amount="2400.00", payment_method="cash",
        lender="Aunt", lender_type="family_informal", term_months=24,
    ), db, business)
    close_month(business.id, MonthEndCloseRequest(period=date(2026, 7, 1)), db, business)
    assert balances(db, business)["short_term_borrowings"] == Decimal("1200.00")
    assert balances(db, business)["short_term_bank_loans"] == Decimal("0")

    loan = db.query(LoanRecord).filter_by(lender="Aunt").one()
    create_transaction(business.id, TransactionCreate(
        transaction_date=date(2026, 8, 5), transaction_type="loan_repayment", amount="100.00", payment_method="cash", loan_id=loan.id,
    ), db, business)
    assert balances(db, business)["short_term_borrowings"] == Decimal("1100.00")
