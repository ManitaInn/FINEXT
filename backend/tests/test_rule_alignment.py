"""Checks that the engine follows the FINEXT rule workbooks.

Covers the accounting entry rules (loans, current portion, supplier returns,
mark as paid), the statement map (equity lines), the ratio framework (DSCR on
scheduled instalments) and the AI trigger rules that are not plain ratios.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.business_routes import save_opening_position
from app.api.month_end_routes import close_month
from app.api.transaction_routes import (
    SettlementRequest,
    create_transaction,
    reverse_transaction,
    settle_transaction,
)
from app.database import Base
from app.tables.account_balance import AccountBalance, AccountName as A
from app.tables.business import Business
from app.tables.inventory_item import InventoryItem
from app.tables.loan import LoanRecord
from app.tables.opening_position import OpeningPosition
from app.tables.party_balance import PartyBalance
from app.tables.transaction import Transaction
from app.schemas.business import OpeningPositionCreate
from app.schemas.month_end import MonthEndCloseRequest
from app.schemas.transaction import TransactionCreate
from app.services.ai_triggers import build_trigger_signals
from app.services.financial_ratios import build_ratio_framework
from app.services.financial_statements import build_template_statements
from app.services.journal import record_journal_entry

D = Decimal


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _business(db, cash="1000.00"):
    business = Business(
        business_name="Rule test shop",
        owner_name="Test owner",
        contact="rules@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    save_opening_position(
        db,
        business.id,
        OpeningPositionCreate(entry_method="start_fresh", cash=cash, owners_equity=cash),
    )
    return business


def _post(db, business, **fields):
    fields.setdefault("transaction_date", date.today())
    return create_transaction(business.id, TransactionCreate(**fields), db, business)


def _balances(db, business):
    return {row.account: row.balance for row in db.query(AccountBalance).filter_by(business_id=business.id)}


def _errors(exc_info):
    detail = exc_info.value.detail
    return " ".join(detail["errors"]) if isinstance(detail, dict) else str(detail)


# --------------------------------------------------------------------------- loans
def test_loan_received_requires_lender_type_and_term():
    with pytest.raises(ValidationError, match="lender is required"):
        TransactionCreate(
            transaction_date=date.today(), transaction_type="loan_received",
            amount="100", payment_method="cash",
        )
    with pytest.raises(ValidationError, match="loan_id is required"):
        TransactionCreate(
            transaction_date=date.today(), transaction_type="loan_repayment",
            amount="100", payment_method="cash",
        )


def test_month_end_moves_only_the_twelve_month_portion_and_repayments_use_it_first(db):
    business = _business(db)
    period = (date.today().replace(day=1) - timedelta(days=1)).replace(day=1)
    loan_txn = _post(
        db, business, transaction_date=period, transaction_type="loan_received",
        amount="2400.00", payment_method="bank", lender="ABA", lender_type="bank_mfi", term_months=24,
    )
    loan = db.query(LoanRecord).filter_by(origin_transaction_id=loan_txn.id).one()
    assert loan.account_name == A.LONG_TERM_LOANS.value

    close_month(business.id, MonthEndCloseRequest(period=period), db, business)
    db.refresh(loan)
    assert loan.current_portion == D("1200.00")  # 12 instalments of 100
    balances = _balances(db, business)
    assert balances[A.SHORT_TERM_BANK_LOANS.value] == D("1200.00")
    assert balances[A.LONG_TERM_LOANS.value] == D("1200.00")

    repayment = _post(
        db, business, transaction_type="loan_repayment", amount="110.00",
        interest_amount="10.00", payment_method="bank", loan_id=loan.id,
    )
    assert repayment.current_portion_amount == D("100.00")
    db.refresh(loan)
    assert (loan.outstanding_balance, loan.current_portion) == (D("2300.00"), D("1100.00"))
    balances = _balances(db, business)
    assert balances[A.SHORT_TERM_BANK_LOANS.value] == D("1100.00")
    assert balances[A.LONG_TERM_LOANS.value] == D("1200.00")

    reverse_transaction(business.id, repayment.id, db, business)
    db.refresh(loan)
    assert (loan.outstanding_balance, loan.current_portion) == (D("2400.00"), D("1200.00"))
    assert _balances(db, business)[A.SHORT_TERM_BANK_LOANS.value] == D("1200.00")


# --------------------------------------------------------------------------- mark as paid
def test_mark_as_paid_allows_partial_payments_but_not_more_than_the_open_item(db):
    business = _business(db)
    sale = _post(
        db, business, transaction_type="sale", amount="100.00", amount_paid="0",
        payment_method="cash", party_name="Sok",
    )
    first = settle_transaction(business.id, sale.id, db, business, SettlementRequest(amount=D("30.00")))
    assert first.amount == D("30.00")

    with pytest.raises(HTTPException) as exc:
        _post(
            db, business, transaction_type="customer_payment", amount="80.00",
            payment_method="cash", party_name="Sok", linked_transaction_id=sale.id,
        )
    assert "exceeds the open balance" in _errors(exc)

    with pytest.raises(HTTPException):
        settle_transaction(business.id, sale.id, db, business, SettlementRequest(amount=D("70.01")))

    rest = settle_transaction(business.id, sale.id, db, business)
    assert rest.amount == D("70.00")
    with pytest.raises(HTTPException) as exc:
        settle_transaction(business.id, sale.id, db, business)
    assert exc.value.status_code == 409


# --------------------------------------------------------------------------- supplier return
def test_supplier_return_credits_inventory_and_reduces_payable_or_refunds_cash(db):
    business = _business(db)
    purchase = _post(
        db, business, transaction_type="stock_materials", amount="100.00", amount_paid="0",
        payment_method="cash", party_name="Acme", item_name="Rice", quantity="10",
    )
    _post(
        db, business, transaction_type="supplier_return", amount="20.00", party_name="Acme",
        item_name="Rice", quantity="2", return_of_transaction_id=purchase.id,
    )
    balances = _balances(db, business)
    assert balances[A.ACCOUNTS_PAYABLE.value] == D("80.00")
    assert balances[A.INVENTORY.value] == D("80.00")
    rice = db.query(InventoryItem).filter_by(business_id=business.id, item_key="rice").one()
    assert (rice.quantity, rice.total_cost) == (D("8.000"), D("80.00"))

    with pytest.raises(HTTPException) as exc:
        _post(
            db, business, transaction_type="supplier_return", amount="90.00", payment_method="cash",
            party_name="Acme", item_name="Rice", quantity="9", return_of_transaction_id=purchase.id,
        )
    assert "exceed the original purchase" in _errors(exc)

    _post(
        db, business, transaction_type="supplier_return", amount="10.00", payment_method="cash",
        party_name="Acme", item_name="Rice", quantity="1", return_of_transaction_id=purchase.id,
    )
    balances = _balances(db, business)
    assert balances[A.CASH.value] == D("1010.00")
    assert balances[A.INVENTORY.value] == D("70.00")


# --------------------------------------------------------------------------- statements
def test_balance_sheet_equity_lines_follow_the_statement_map(db):
    business = _business(db, cash="0.00")
    entries = [
        (date(2025, 1, 10), [(A.CASH, D("100")), (A.REVENUE, D("100"))]),
        (date(2025, 1, 20), [(A.OWNER_WITHDRAWAL, D("30")), (A.CASH, D("-30"))]),
        (date(2025, 2, 10), [(A.CASH, D("50")), (A.REVENUE, D("50"))]),
        (date(2025, 2, 20), [(A.OWNER_WITHDRAWAL, D("20")), (A.CASH, D("-20"))]),
    ]
    for entry_date, effects in entries:
        record_journal_entry(db, business.id, entry_date, effects)

    statements = build_template_statements(
        db, business.id, date(2025, 2, 1), date(2025, 2, 28), date(2025, 1, 1), date(2025, 1, 31)
    )
    current = statements["balance_sheet"]["current"]
    assert current["retained_earnings_brought_forward"] == D("70")  # 100 profit - 30 drawings
    assert current["net_profit_for_period"] == D("50")
    assert current["owners_drawings"] == D("20")  # this period only
    assert current["balance_check"] == D("0.00")
    cash_flow = statements["cash_flow_statement"]
    assert cash_flow["financing_activities"]["owners_drawings"] == D("-20")
    assert cash_flow["cash_check"] == D("0.00")


# --------------------------------------------------------------------------- ratios
def test_dscr_uses_scheduled_instalments_even_when_payments_are_missed(db):
    business = _business(db, cash="0.00")
    position = db.query(OpeningPosition).filter_by(business_id=business.id).one()
    position.as_of_date = date(2025, 4, 30)
    record_journal_entry(
        db, business.id, date(2025, 4, 30),
        [(A.CASH, D("10000")), (A.LONG_TERM_LOANS, D("1200")), (A.OWNER_CAPITAL, D("8800"))],
        source_type="opening_position",
    )
    db.add(
        LoanRecord(
            business_id=business.id, lender="Bank", lender_type="bank_mfi", term_months=12,
            account_name=A.LONG_TERM_LOANS.value, principal=D("1200"), outstanding_balance=D("1200"),
            start_date=date(2025, 4, 30),
        )
    )
    for month in (5, 6, 7):
        record_journal_entry(
            db, business.id, date(2025, month, 10),
            [(A.CASH, D("800")), (A.REVENUE, D("1000")), (A.RENT_EXPENSE, D("200"))],
        )
    db.commit()

    framework = build_ratio_framework(db, business.id, today=date(2025, 8, 15))
    dscr = next(row for row in framework["ratios"] if row["key"] == "dscr")
    # Quarter EBITDA 2400 / (3 scheduled instalments of 100 + no interest); no repayment was recorded.
    assert dscr["value"] == D("8.00")
    assert dscr["available"] is True


# --------------------------------------------------------------------------- AI triggers
def _ledger_business(db, opening_cash):
    business = _business(db, cash="0.00")
    position = db.query(OpeningPosition).filter_by(business_id=business.id).one()
    position.as_of_date = date(2025, 4, 30)
    record_journal_entry(
        db, business.id, date(2025, 4, 30),
        [(A.CASH, D(opening_cash)), (A.OWNER_CAPITAL, D(opening_cash))],
        source_type="opening_position",
    )
    return business


def test_triggers_flag_short_cash_and_overdue_customers_and_suppliers(db):
    business = _ledger_business(db, "2000")
    for month in (5, 6, 7):
        record_journal_entry(
            db, business.id, date(2025, month, 10),
            [(A.CASH, D("-600")), (A.REVENUE, D("300")), (A.RENT_EXPENSE, D("900"))],
        )
    db.add_all(
        [
            Transaction(
                business_id=business.id, transaction_date=date(2025, 5, 1), transaction_type="stock_materials",
                amount=D("100"), amount_paid=D("0"), party_name="Acme",
            ),
            PartyBalance(
                business_id=business.id, party_type="supplier", party_name="Acme", party_key="acme",
                opening_balance=D("0"), balance=D("100"),
            ),
            Transaction(
                business_id=business.id, transaction_date=date(2025, 7, 1), transaction_type="sale",
                amount=D("50"), amount_paid=D("0"), party_name="Sok",
            ),
            PartyBalance(
                business_id=business.id, party_type="customer", party_name="Sok", party_key="sok",
                opening_balance=D("0"), balance=D("50"),
            ),
        ]
    )
    db.commit()

    signals = {s["trigger"]: s for s in build_trigger_signals(db, business.id, today=date(2025, 8, 15))}
    assert signals[9]["severity"] == "high"  # 200 cash / 900 usual expenses = 0.22 months
    assert signals[9]["value"] == D("0.22")
    # Ages are measured at the end of the last finished month (31 July), like the ratios.
    assert signals[8]["severity"] == "high" and signals[8]["value"] == 91  # bill unpaid 91 days at 31 July
    assert signals[7]["severity"] == "medium" and signals[7]["value"] == 30  # sale unpaid 30 days at 31 July


def test_triggers_flag_sales_spike_and_no_longer_raise_dropped_checks(db):
    business = _ledger_business(db, "5000")
    for month in (5, 6, 7):
        record_journal_entry(
            db, business.id, date(2025, month, 10),
            [(A.CASH, D("800")), (A.REVENUE, D("1000")), (A.RENT_EXPENSE, D("200"))],
        )
        record_journal_entry(
            db, business.id, date(2025, month, 20),
            [(A.OWNER_WITHDRAWAL, D("900")), (A.CASH, D("-900"))],
        )
    record_journal_entry(db, business.id, date(2025, 8, 5), [(A.CASH, D("2100")), (A.REVENUE, D("2100"))])
    db.add(
        Transaction(
            business_id=business.id, transaction_date=date(2025, 8, 10), transaction_type="loan_received",
            amount=D("500"), amount_paid=D("500"),
        )
    )
    db.commit()

    weak_dscr = {"ratios": [{"key": "dscr", "value": D("1.10")}]}
    signals = {
        s["trigger"]: s
        for s in build_trigger_signals(db, business.id, weak_dscr, today=date(2025, 8, 15))
    }
    assert signals[2]["severity"] == "high"  # 2100 is more than double the 1000 average
    assert signals[2]["category"] == "Record check"
    # Dropped as overlapping: #10 profit without cash (cash-flow streak covers it) and
    # #14 new loan while weak (the DSCR and cash-runway checks cover it).
    assert 10 not in signals and 14 not in signals


# --------------------------------------------------------------------------- found by the full-app check
def test_reversal_works_when_a_product_sale_has_no_tracked_item(db):
    business = _business(db)
    _post(db, business, transaction_type="stock_materials", amount="300.00", payment_method="cash",
          item_name="Rice", quantity="10")
    # A sale entered with a cost but no product name moves no tracked stock.
    _post(db, business, transaction_type="product_sale", amount="400.00", cost="200.00", payment_method="cash")
    drawing = _post(db, business, transaction_type="owner_drawings", amount="50.00", payment_method="cash")
    reversal = reverse_transaction(business.id, drawing.id, db, business)
    assert reversal.reversal_of_id == drawing.id


def test_statements_compare_whole_calendar_months_of_different_lengths(db):
    from app.api.financial_statements_routes import get_financial_statements

    business = _business(db)
    september = get_financial_statements(
        business.id, date(2026, 9, 1), date(2026, 9, 30), date(2026, 8, 1), date(2026, 8, 31), db, business
    )
    assert september["periods"]["prior_start"] == date(2026, 8, 1)
    with pytest.raises(HTTPException):
        get_financial_statements(
            business.id, date(2026, 9, 1), date(2026, 9, 30), date(2026, 8, 5), date(2026, 8, 31), db, business
        )


# --------------------------------------------------------------------------- opening long-term loans
def test_opening_long_term_loans_need_a_term_and_are_reclassified_at_month_end(db):
    with pytest.raises(ValidationError, match="months left to repay"):
        OpeningPositionCreate(entry_method="start_fresh", cash="3000.00", long_term_loans="2400.00", owners_equity="600.00")

    business = Business(
        business_name="Opening loan shop", owner_name="Owner", contact="opening-loan@example.com",
        business_type="retail", location="Test", registration_status="unregistered", years_of_operation=1,
    )
    db.add(business)
    db.commit()
    period = (date.today().replace(day=1) - timedelta(days=1)).replace(day=1)
    save_opening_position(
        db,
        business.id,
        OpeningPositionCreate(
            entry_method="historical", as_of_date=period - timedelta(days=1), cash="3000.00",
            long_term_loans="2400.00", long_term_loans_term_months=24, owners_equity="600.00",
        ),
    )
    loan = db.query(LoanRecord).filter_by(business_id=business.id, account_name="long_term_loans").one()
    assert loan.term_months == 24

    close_month(business.id, MonthEndCloseRequest(period=period), db, business)
    db.refresh(loan)
    assert loan.current_portion == D("1200.00")  # 12 of the 24 monthly instalments of 100
    assert _balances(db, business)[A.SHORT_TERM_BANK_LOANS.value] == D("1200.00")


def test_a_loan_without_a_term_can_be_given_one_once(db):
    from app.api.transaction_routes import LoanTermUpdate, set_loan_term

    business = _business(db)
    loan = LoanRecord(
        business_id=business.id, lender="Opening long-term loan", account_name="long_term_loans",
        principal=D("1000"), outstanding_balance=D("1000"), start_date=date.today(),
    )
    db.add(loan)
    db.commit()
    updated = set_loan_term(business.id, loan.id, LoanTermUpdate(term_months=20), db, business)
    assert updated["term_months"] == 20
    with pytest.raises(HTTPException) as exc:
        set_loan_term(business.id, loan.id, LoanTermUpdate(term_months=30), db, business)
    assert exc.value.status_code == 409
