from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.business_routes import save_opening_position
from app.api.month_end_routes import close_month, preview_month_end
from app.api.transaction_routes import create_transaction, list_transactions, reverse_transaction
from app.database import Base
from app.tables.account_balance import AccountBalance
from app.tables.business import Business
from app.tables.fixed_asset import FixedAsset
from app.tables.inventory_item import InventoryItem
from app.tables.journal_entry import JournalEntry
from app.tables.loan import LoanRecord
from app.tables.month_end_close import MonthEndClose
from app.tables.transaction import Transaction
from app.schemas.business import OpeningPositionCreate
from app.schemas.month_end import MonthEndCloseRequest
from app.schemas.transaction import TransactionCreate


def test_transaction_list_supports_inclusive_date_range():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Date filter test",
        owner_name="Test owner",
        contact="date-filter@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    for entry_date in (date(2026, 9, 30), date(2026, 10, 1), date(2026, 10, 31), date(2026, 11, 1)):
        db.add(
            Transaction(
                business_id=business.id,
                transaction_date=entry_date,
                transaction_type="other_income",
                amount=Decimal("10.00"),
            )
        )
    db.commit()
    try:
        results = list_transactions(
            business.id,
            start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 31),
            limit=50,
            db=db,
            _business=business,
        )
        assert [transaction.transaction_date for transaction in results] == [
            date(2026, 10, 31),
            date(2026, 10, 1),
        ]
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_posted_transaction_journals_and_reverses_without_deleting_original():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Test store",
        owner_name="Test owner",
        contact="test@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    try:
        save_opening_position(
            db,
            business.id,
            OpeningPositionCreate(
                entry_method="start_fresh",
                cash="1000.00",
                owners_equity="1000.00",
            ),
        )
        transaction = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="owner_capital",
                amount="100.00",
                payment_method="cash",
            ),
            db,
            business,
        )
        original_entry = (
            db.query(JournalEntry)
            .filter(JournalEntry.transaction_id == transaction.id)
            .one()
        )
        assert sum((line.debit for line in original_entry.lines), Decimal(0)) == Decimal("100.00")
        assert sum((line.credit for line in original_entry.lines), Decimal(0)) == Decimal("100.00")

        reversal = reverse_transaction(business.id, transaction.id, db, business)

        assert reversal.reversal_of_id == transaction.id
        assert db.query(Transaction).filter(Transaction.id == transaction.id).one()
        assert db.query(Transaction).filter(Transaction.id == reversal.id).one()
        reversal_entry = (
            db.query(JournalEntry)
            .filter(JournalEntry.transaction_id == reversal.id)
            .one()
        )
        assert reversal_entry.reversal_of_id == original_entry.id
        assert {
            line.account_name: (line.debit, line.credit)
            for line in reversal_entry.lines
        } == {
            line.account_name: (line.credit, line.debit)
            for line in original_entry.lines
        }

        with db.begin_nested():
            try:
                reverse_transaction(business.id, transaction.id, db, business)
            except HTTPException as exc:
                assert exc.status_code == 409
            else:
                raise AssertionError("A transaction that was already reversed was accepted")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_month_end_preview_and_confirm_post_depreciation_and_adjustments():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Month end test store",
        owner_name="Test owner",
        contact="month-end-test@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    try:
        save_opening_position(
            db,
            business.id,
            OpeningPositionCreate(
                entry_method="historical",
                cash="5000.00",
                prepaid_expenses="100.00",
                owners_equity="5100.00",
            ),
        )
        today = date.today()
        period = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
        create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=period,
                transaction_type="equipment_purchase",
                amount="1200.00",
                payment_method="cash",
                asset_name="Delivery bike",
                useful_life_years=10,
            ),
            db,
            business,
        )
        create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=period,
                transaction_type="loan_received",
                amount="500.00",
                payment_method="bank",
                lender="Test Bank",
                lender_type="bank_mfi",
                term_months=24,
            ),
            db,
            business,
        )
        create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=period,
                transaction_type="inventory_purchase",
                amount="100.00",
                payment_method="cash",
                item_name="Rice",
                quantity="10",
            ),
            db,
            business,
        )
        loan = db.query(LoanRecord).filter_by(lender="Test Bank").one()
        request = MonthEndCloseRequest(
            period=period,
            accruals=[{"account": "utilities_expense", "amount": "20", "description": "Utility bill"}],
            prepaid_releases=[{"account": "rent_expense", "amount": "10", "description": "Monthly rent"}],
            stock_counts=[{"item_name": "Rice", "actual_quantity": "9"}],
        )

        preview = preview_month_end(business.id, request, db, business)
        assert preview["depreciation"][0]["amount"] == Decimal("10.00")
        # System generated: only the next 12 instalments (12 x 500/24) move from 2600 to 2400.
        assert preview["loan_reclassifications"] == [
            {
                "loan_id": loan.id,
                "lender": "Test Bank",
                "from_account": "long_term_loans",
                "to_account": "short_term_bank_loans",
                "amount": Decimal("249.96"),
                "current_portion_after": Decimal("249.96"),
            }
        ]
        assert preview["stock_count_adjustments"][0]["quantity_delta"] == Decimal("-1")
        assert db.query(MonthEndClose).filter_by(business_id=business.id).count() == 0

        result = close_month(business.id, request, db, business)
        assert result["closed"] is True
        assert db.query(MonthEndClose).filter_by(business_id=business.id).count() == 1
        asset = db.query(FixedAsset).filter_by(asset_name="Delivery bike").one()
        assert asset.accumulated_depreciation == Decimal("10.00")
        assert asset.months_depreciated == 1
        item = db.query(InventoryItem).filter_by(item_key="rice").one()
        assert item.quantity == Decimal("9.000")
        db.refresh(loan)
        assert loan.account_name == "long_term_loans"
        assert loan.current_portion == Decimal("249.96")
        balances = {row.account: row.balance for row in db.query(AccountBalance).filter_by(business_id=business.id)}
        assert balances["short_term_bank_loans"] == Decimal("249.96")
        assert balances["long_term_loans"] == Decimal("250.04")

        journal = db.query(JournalEntry).filter_by(id=result["journal_entry_id"]).one()
        assert sum((line.debit for line in journal.lines), Decimal(0)) == sum(
            (line.credit for line in journal.lines), Decimal(0)
        )
        later_expense = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=today,
                transaction_type="utilities",
                amount="5.00",
                payment_method="cash",
            ),
            db,
            business,
        )
        reverse_transaction(business.id, later_expense.id, db, business)
        db.refresh(asset)
        db.refresh(item)
        assert asset.accumulated_depreciation == Decimal("10.00")
        assert item.quantity == Decimal("9.000")
        assert item.total_cost == Decimal("90.00")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_loan_balance_is_created_reduced_and_restored_by_reversals():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Loan test store",
        owner_name="Test owner",
        contact="loan-test@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    try:
        save_opening_position(
            db,
            business.id,
            OpeningPositionCreate(
                entry_method="start_fresh",
                cash="1000.00",
                customer_deposits="20.00",
                customer_deposit_balances=[{"party_name": "Customer", "amount": "20.00"}],
                owners_equity="980.00",
            ),
        )
        loan_transaction = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="loan_received",
                amount="500.00",
                payment_method="bank",
                lender="Test Bank",
                lender_type="bank_mfi",
                term_months=24,
            ),
            db,
            business,
        )
        loan = db.query(LoanRecord).filter_by(origin_transaction_id=loan_transaction.id).one()
        assert loan.outstanding_balance == Decimal("500.00")

        repayment = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="loan_repayment",
                amount="120.00",
                payment_method="bank",
                loan_id=loan.id,
                interest_amount="20.00",
            ),
            db,
            business,
        )
        assert loan.outstanding_balance == Decimal("400.00")

        reverse_transaction(business.id, repayment.id, db, business)
        db.refresh(loan)
        assert loan.outstanding_balance == Decimal("500.00")

        reverse_transaction(business.id, loan_transaction.id, db, business)
        db.refresh(loan)
        assert loan.outstanding_balance == Decimal("0.00")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_credit_sale_can_be_settled_and_settlement_reversed():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Settlement test store",
        owner_name="Test owner",
        contact="settlement-test@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    try:
        save_opening_position(
            db,
            business.id,
            OpeningPositionCreate(
                entry_method="start_fresh",
                cash="1000.00",
                customer_deposits="20.00",
                customer_deposit_balances=[{"party_name": "Customer", "amount": "20.00"}],
                owners_equity="980.00",
            ),
        )
        sale = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="sale",
                amount="100.00",
                amount_paid="40.00",
                payment_method="cash",
                party_name="Customer",
            ),
            db,
            business,
        )
        from app.api.transaction_routes import settle_transaction

        payment = settle_transaction(business.id, sale.id, db, business)
        assert payment.amount == Decimal("60.00")
        assert payment.linked_transaction_id == sale.id
        reversal = reverse_transaction(business.id, payment.id, db, business)
        assert reversal.linked_transaction_id == sale.id

        second_payment = settle_transaction(business.id, sale.id, db, business)
        assert second_payment.amount == Decimal("60.00")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_customer_deposit_application_and_sales_return_post_correct_accounts():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Returns test store",
        owner_name="Test owner",
        contact="returns-test@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    try:
        save_opening_position(
            db,
            business.id,
            OpeningPositionCreate(
                entry_method="start_fresh",
                cash="1000.00",
                customer_deposits="20.00",
                customer_deposit_balances=[{"party_name": "Customer", "amount": "20.00"}],
                owners_equity="980.00",
            ),
        )
        create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="customer_deposit",
                amount="80.00",
                payment_method="cash",
                party_name="Customer",
            ),
            db,
            business,
        )
        create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="sale",
                amount="100.00",
                amount_paid="0.00",
                payment_method="cash",
                party_name="Customer",
            ),
            db,
            business,
        )
        application = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="deposit_application",
                amount="100.00",
                party_name="Customer",
            ),
            db,
            business,
        )
        balances = {
            row.account: row.balance
            for row in db.query(AccountBalance).filter_by(business_id=business.id).all()
        }
        assert balances["customer_deposits"] == Decimal("0.00")
        assert balances["accounts_receivable"] == Decimal("0.00")

        credit_sale = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="sale",
                amount="30.00",
                amount_paid="0.00",
                payment_method="cash",
                party_name="Customer",
            ),
            db,
            business,
        )
        credit_note = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="sales_return",
                amount="10.00",
                payment_method=None,
                party_name="Customer",
                return_of_transaction_id=credit_sale.id,
            ),
            db,
            business,
        )
        assert credit_note.payment_method is None
        assert db.query(AccountBalance).filter_by(
            business_id=business.id, account="accounts_receivable"
        ).one().balance == Decimal("20.00")

        purchase = TransactionCreate(
            transaction_date=date.today(),
            transaction_type="inventory_purchase",
            amount="100.00",
            payment_method="cash",
            item_name="Rice",
            quantity="10",
        )
        create_transaction(business.id, purchase, db, business)
        sale = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="product_sale",
                amount="100.00",
                payment_method="cash",
                party_name="Customer",
                item_name="Rice",
                quantity="5",
                cost="50.00",
            ),
            db,
            business,
        )
        refund = create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date.today(),
                transaction_type="sales_return",
                amount="20.00",
                payment_method="cash",
                party_name="Customer",
                return_of_transaction_id=sale.id,
                item_name="Rice",
                quantity="1",
                cost="10.00",
            ),
            db,
            business,
        )
        assert refund.return_of_transaction_id == sale.id
        assert db.query(JournalEntry).filter_by(transaction_id=refund.id).one()
        assert application.transaction_type == "deposit_application"
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_month_end_accruals_reverse_on_the_first_of_next_month():
    from app.services.financial_statements import build_template_statements

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    business = Business(
        business_name="Accrual shop",
        owner_name="Owner",
        contact="accrual@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    try:
        save_opening_position(
            db, business.id,
            OpeningPositionCreate(entry_method="start_fresh", as_of_date=date(2026, 7, 1), cash="500"),
        )
        db.commit()
        close_month(
            business.id,
            MonthEndCloseRequest(
                period=date(2026, 8, 1),
                accruals=[{"account": "utilities_expense", "amount": "50", "description": "August power"}],
            ),
            db,
            business,
        )
        # The real August bill arrives and is paid in September.
        create_transaction(
            business.id,
            TransactionCreate(
                transaction_date=date(2026, 9, 5),
                transaction_type="utilities",
                amount="50.00",
                payment_method="cash",
            ),
            db,
            business,
        )

        balances = {row.account: row.balance for row in db.query(AccountBalance).filter_by(business_id=business.id)}
        assert balances["accrued_expenses"] == Decimal("0")
        assert balances["utilities_expense"] == Decimal("50.00")  # counted once, not twice

        august = build_template_statements(
            db, business.id, date(2026, 8, 1), date(2026, 8, 31), date(2026, 7, 1), date(2026, 7, 31)
        )
        september = build_template_statements(
            db, business.id, date(2026, 9, 1), date(2026, 9, 30), date(2026, 8, 1), date(2026, 8, 31)
        )
        assert august["income_statement"]["current"]["utilities_expense"] == Decimal("50.00")
        assert august["balance_sheet"]["current"]["accrued_expenses_and_taxes_payable"] == Decimal("50.00")
        assert september["income_statement"]["current"]["utilities_expense"] == Decimal("0")
        assert september["balance_sheet"]["current"]["accrued_expenses_and_taxes_payable"] == Decimal("0")

        from app.api.month_end_routes import list_month_end_closes

        (closed,) = list_month_end_closes(business.id, db, business)
        posted = {line["account_name"]: (line["debit"], line["credit"]) for line in closed["journal_lines"]}
        assert posted["utilities_expense"] == (Decimal("50.00"), Decimal("0"))
        assert posted["accrued_expenses"] == (Decimal("0"), Decimal("50.00"))
        assert closed["details"]["depreciation"] == []
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reversal_is_dated_with_the_original_so_the_mistake_leaves_its_month():
    from app.services.financial_statements import build_template_statements

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    business = Business(
        business_name="Reversal shop",
        owner_name="Owner",
        contact="reversal@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    try:
        save_opening_position(
            db, business.id,
            OpeningPositionCreate(entry_method="start_fresh", as_of_date=date(2026, 6, 30), cash="500"),
        )
        db.commit()
        mistake = create_transaction(
            business.id,
            TransactionCreate(transaction_date=date(2026, 7, 16), transaction_type="marketing", amount="50.00", payment_method="cash"),
            db,
            business,
        )
        reversal = reverse_transaction(business.id, mistake.id, db, business)

        assert reversal.transaction_date == date(2026, 7, 16)
        july = build_template_statements(db, business.id, date(2026, 7, 1), date(2026, 7, 31), date(2026, 6, 1), date(2026, 6, 30))
        assert july["income_statement"]["current"]["marketing_expense"] == Decimal("0")
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
