"""Every transaction type must change exactly the accounts an accountant would expect.

The statements always balance even when an amount lands in the wrong account (rent
posted as wages still balances), so balance checks cannot catch that kind of mistake.
This test pins down, for every transaction type, which accounts go up and which go down.
Adding a transaction type without adding its expected effects here fails the test.
"""
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from app.services.accounting import build_effects
from app.services.journal import DEBIT_NORMAL_ACCOUNTS
from app.tables.account_balance import AccountName as A
from app.tables.transaction import PaymentMethod as P, TransactionType as T


def tx(transaction_type, amount="100", payment_method=P.CASH, **fields):
    defaults = dict(
        amount_paid=None, cost=None, quantity=None, to_account=None, lender_type=None,
        term_months=None, interest_amount=None, loan_account=None,
        current_portion_amount=None, current_portion_account=None,
    )
    defaults.update(fields)
    return SimpleNamespace(
        transaction_type=transaction_type,
        amount=None if amount is None else D(amount),
        payment_method=payment_method,
        **{k: (D(v) if isinstance(v, str) and k in {"amount_paid", "cost", "quantity", "interest_amount", "current_portion_amount"} else v) for k, v in defaults.items()},
    )


# (case name, transaction, cogs, expected change per account: + goes up, - goes down)
CASES = [
    # Money in
    ("cash sale", tx(T.SALE), None, {A.REVENUE: 100, A.CASH: 100}),
    ("sale part on credit", tx(T.SALE, amount_paid="60"), None,
     {A.REVENUE: 100, A.CASH: 60, A.ACCOUNTS_RECEIVABLE: 40}),
    ("product sale with stock cost", tx(T.PRODUCT_SALE, cost="70"), None,
     {A.REVENUE: 100, A.CASH: 100, A.COGS: 70, A.INVENTORY: -70}),
    ("customer pays what they owe", tx(T.CUSTOMER_PAYMENT, payment_method=P.BANK), None,
     {A.BANK: 100, A.ACCOUNTS_RECEIVABLE: -100}),
    ("customer pays a deposit", tx(T.CUSTOMER_DEPOSIT), None, {A.CASH: 100, A.CUSTOMER_DEPOSITS: 100}),
    ("deposit used against a sale", tx(T.DEPOSIT_APPLICATION, payment_method=None), None,
     {A.CUSTOMER_DEPOSITS: -100, A.ACCOUNTS_RECEIVABLE: -100}),
    ("sales return refunded, stock back", tx(T.SALES_RETURN, cost="30"), None,
     {A.SALES_RETURNS: 100, A.CASH: -100, A.INVENTORY: 30, A.COGS: -30}),
    ("sales return as credit note", tx(T.SALES_RETURN, payment_method=None), None,
     {A.SALES_RETURNS: 100, A.ACCOUNTS_RECEIVABLE: -100}),
    ("other income", tx(T.OTHER_INCOME), None, {A.CASH: 100, A.OTHER_INCOME: 100}),
    # Money out: expenses
    ("rent", tx(T.RENT), None, {A.RENT_EXPENSE: 100, A.CASH: -100}),
    ("wages", tx(T.WAGES), None, {A.WAGES_EXPENSE: 100, A.CASH: -100}),
    ("utilities", tx(T.UTILITIES), None, {A.UTILITIES_EXPENSE: 100, A.CASH: -100}),
    ("utilities bill not yet paid", tx(T.UTILITIES, amount_paid="0"), None,
     {A.UTILITIES_EXPENSE: 100, A.ACCOUNTS_PAYABLE: 100}),
    ("transport", tx(T.TRANSPORT), None, {A.TRANSPORT_EXPENSE: 100, A.CASH: -100}),
    ("marketing", tx(T.MARKETING), None, {A.MARKETING_EXPENSE: 100, A.CASH: -100}),
    ("repairs", tx(T.REPAIRS), None, {A.REPAIRS_EXPENSE: 100, A.CASH: -100}),
    ("fees and licences", tx(T.FEES_LICENCES), None, {A.LICENCES_EXPENSE: 100, A.CASH: -100}),
    ("other cost", tx(T.OTHER_COST), None, {A.OTHER_EXPENSE: 100, A.CASH: -100}),
    ("general operating expense", tx(T.OPERATING_EXPENSE), None, {A.OPERATING_EXPENSE: 100, A.CASH: -100}),
    ("untracked goods for resale", tx(T.GOODS_FOR_RESALE), None, {A.COGS: 100, A.CASH: -100}),
    ("income tax", tx(T.INCOME_TAX, payment_method=P.BANK), None, {A.INCOME_TAX_EXPENSE: 100, A.BANK: -100}),
    # Stock and equipment
    ("stock bought part on credit", tx(T.INVENTORY_PURCHASE, amount_paid="60"), None,
     {A.INVENTORY: 100, A.CASH: -60, A.ACCOUNTS_PAYABLE: 40}),
    ("stock materials", tx(T.STOCK_MATERIALS), None, {A.INVENTORY: 100, A.CASH: -100}),
    ("stock sold (cost)", tx(T.INVENTORY_SOLD, amount=None, payment_method=None), D("70"),
     {A.COGS: 70, A.INVENTORY: -70}),
    ("stock returned to supplier for cash", tx(T.SUPPLIER_RETURN), None, {A.INVENTORY: -100, A.CASH: 100}),
    ("stock returned to supplier as credit", tx(T.SUPPLIER_RETURN, payment_method=None), None,
     {A.INVENTORY: -100, A.ACCOUNTS_PAYABLE: -100}),
    ("stock count found less", tx(T.INVENTORY_ADJUSTMENT, amount="20", quantity="-2"), None,
     {A.INVENTORY: -20, A.COGS: 20}),
    ("stock count found more", tx(T.INVENTORY_ADJUSTMENT, amount="20", quantity="2"), None,
     {A.INVENTORY: 20, A.COGS: -20}),
    ("supplier paid", tx(T.SUPPLIER_PAYMENT, payment_method=P.BANK), None,
     {A.ACCOUNTS_PAYABLE: -100, A.BANK: -100}),
    ("fixed asset bought", tx(T.FIXED_ASSET_PURCHASE, payment_method=P.BANK), None,
     {A.FIXED_ASSETS: 100, A.BANK: -100}),
    ("equipment bought part on credit", tx(T.EQUIPMENT_PURCHASE, payment_method=P.BANK, amount_paid="30"), None,
     {A.FIXED_ASSETS: 100, A.BANK: -30, A.ACCOUNTS_PAYABLE: 70}),
    # Loans
    ("bank loan, 12 months", tx(T.LOAN_RECEIVED, payment_method=P.BANK, lender_type="bank_mfi", term_months=12), None,
     {A.BANK: 100, A.SHORT_TERM_BANK_LOANS: 100}),
    ("family loan, 6 months", tx(T.LOAN_RECEIVED, lender_type="family_informal", term_months=6), None,
     {A.CASH: 100, A.SHORT_TERM_BORROWINGS: 100}),
    ("bank loan, 24 months", tx(T.LOAN_RECEIVED, payment_method=P.BANK, lender_type="bank_mfi", term_months=24), None,
     {A.BANK: 100, A.LONG_TERM_LOANS: 100}),
    ("loan repayment with interest",
     tx(T.LOAN_REPAYMENT, payment_method=P.BANK, interest_amount="20", loan_account=A.LONG_TERM_LOANS.value,
        current_portion_amount="50", current_portion_account=A.SHORT_TERM_BANK_LOANS.value), None,
     {A.BANK: -100, A.SHORT_TERM_BANK_LOANS: -50, A.LONG_TERM_LOANS: -30, A.INTEREST_EXPENSE: 20}),
    ("interest only payment", tx(T.LOAN_INTEREST_PAYMENT), None, {A.CASH: -100, A.INTEREST_EXPENSE: 100}),
    # Owner and moving money
    ("owner puts money in", tx(T.OWNER_CONTRIBUTION), None, {A.CASH: 100, A.OWNER_CAPITAL: 100}),
    ("owner capital", tx(T.OWNER_CAPITAL, payment_method=P.BANK), None, {A.BANK: 100, A.OWNER_CAPITAL: 100}),
    ("owner takes money out", tx(T.OWNER_WITHDRAWAL), None, {A.CASH: -100, A.OWNER_WITHDRAWAL: 100}),
    ("owner drawings", tx(T.OWNER_DRAWINGS), None, {A.CASH: -100, A.OWNER_WITHDRAWAL: 100}),
    ("move cash to bank", tx(T.TRANSFER, to_account=P.BANK), None, {A.CASH: -100, A.BANK: 100}),
]


@pytest.mark.parametrize(("name", "data", "cogs", "expected"), CASES, ids=[case[0] for case in CASES])
def test_transaction_changes_exactly_the_expected_accounts(name, data, cogs, expected):
    actual = {account: delta for account, delta in build_effects(data, cogs)}
    assert actual == {account: D(value) for account, value in expected.items()}


@pytest.mark.parametrize(("name", "data", "cogs", "expected"), CASES, ids=[case[0] for case in CASES])
def test_every_posting_keeps_debits_equal_to_credits(name, data, cogs, expected):
    debits = sum(delta for account, delta in build_effects(data, cogs) if account in DEBIT_NORMAL_ACCOUNTS)
    credits = sum(delta for account, delta in build_effects(data, cogs) if account not in DEBIT_NORMAL_ACCOUNTS)
    assert debits == credits


def test_every_transaction_type_has_an_expected_posting():
    covered = {case[1].transaction_type for case in CASES}
    missing = sorted(t.value for t in T if t not in covered)
    assert not missing, f"Add expected account effects for: {', '.join(missing)}"


def test_preview_shows_what_saving_records_and_saves_nothing():
    from datetime import date

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.api.business_routes import save_opening_position
    from app.api.transaction_routes import create_transaction, preview_transaction
    from app.database import Base
    from app.schemas.business import OpeningPositionCreate
    from app.schemas.transaction import TransactionCreate
    from app.tables.account_balance import AccountBalance
    from app.tables.business import Business
    from app.tables.journal_entry import JournalEntry, JournalLine
    from app.tables.transaction import Transaction

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        business = Business(business_name="Preview shop", owner_name="Owner", contact="preview@example.com",
                            business_type="retail", location="Test", registration_status="unregistered",
                            years_of_operation=1)
        db.add(business)
        db.commit()
        save_opening_position(db, business.id, OpeningPositionCreate(entry_method="start_fresh", cash="1000", owners_equity="1000"))

        def payload():
            return TransactionCreate(transaction_date=date.today(), transaction_type="rent", amount="400",
                                     payment_method="cash")

        def snapshot():
            return (db.query(Transaction).count(), db.query(JournalEntry).count(),
                    {row.account: row.balance for row in db.query(AccountBalance).filter_by(business_id=business.id)})

        before = snapshot()
        preview = preview_transaction(business.id, payload(), db, business)
        assert snapshot() == before  # nothing saved

        assert {line["account"]: line["change"] for line in preview["lines"]} == {
            "rent_expense": D("400"), "cash": D("-400"),
        }

        saved = create_transaction(business.id, payload(), db, business)
        entry = db.query(JournalEntry).filter_by(transaction_id=saved.id).one()
        recorded = {line.account_name: line.debit - line.credit for line in db.query(JournalLine).filter_by(journal_entry_id=entry.id)}
        assert recorded == {"rent_expense": D("400"), "cash": D("-400")}  # same as the preview
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_every_expense_type_saves_paid_now_and_paid_later():
    """Found by the realistic demo data: 'Fees & licences' crashed on save."""
    from datetime import date

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.api.business_routes import save_opening_position
    from app.api.transaction_routes import create_transaction
    from app.database import Base
    from app.schemas.business import OpeningPositionCreate
    from app.schemas.transaction import TransactionCreate
    from app.tables.business import Business
    from app.tables.transaction import EXPENSE_TRANSACTION_ACCOUNTS, PARTIAL_PAYMENT_TYPES

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        business = Business(business_name="Expense shop", owner_name="Owner", contact="expenses@example.com",
                            business_type="Retail", location="Test", registration_status="unregistered",
                            years_of_operation=1)
        db.add(business)
        db.commit()
        save_opening_position(db, business.id, OpeningPositionCreate(entry_method="start_fresh", cash="5000", owners_equity="5000"))
        for expense_type in [T.OPERATING_EXPENSE, *EXPENSE_TRANSACTION_ACCOUNTS]:
            assert expense_type in PARTIAL_PAYMENT_TYPES, f"{expense_type.value} cannot be paid later"
            extra = {"description": "test"} if expense_type == T.OTHER_COST else {}
            create_transaction(business.id, TransactionCreate(transaction_date=date.today(), transaction_type=expense_type,
                                                              amount="10", payment_method="cash", **extra), db, business)
            create_transaction(business.id, TransactionCreate(transaction_date=date.today(), transaction_type=expense_type,
                                                              amount="10", amount_paid="0", payment_method="cash",
                                                              party_name="Supplier", **extra), db, business)
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
