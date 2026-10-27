"""Tests for the transaction schema, rules R1-R11, validation and balance updates.

These tests do NOT touch the database. Run from the backend folder with:   pytest
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.tables.account_balance import AccountName as A
from app.tables.inventory_item import InventoryItem
from app.tables.opening_position import OpeningPosition
from app.tables.transaction import TransactionType as T
from app.schemas.business import OpeningPositionCreate
from app.schemas.transaction import TransactionCreate
from app.services import accounting, inventory, validation
from app.services.accounting import (
    OPENING_FIELD_MAP,
    AccountingEquationError,
    apply_transaction,
    build_effects,
    check_equation,
    ensure_balances,
    resolve_paid,
)
from app.services.financial_statements import (
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
)
from app.services.journal import record_journal_entry, reverse_journal_entry
from app.services.validation import (
    BusinessNotFoundError,
    TransactionValidationError,
    validate_transaction,
)

D = Decimal


# --------------------------------------------------------------------------- helpers
def tx(**kw):
    """Build a valid-by-default TransactionCreate (100.00 paid in cash) with overrides."""
    base = dict(transaction_date=date.today(), amount="100.00", payment_method="cash")
    base.update(kw)
    return TransactionCreate(**base)


def cogs_for(kw):
    """R7 needs a calculated cost of goods sold; every other type needs none."""
    return D(100) if kw["transaction_type"] == "inventory_sold" else None


def effects(**kw):
    out = {}
    for account, delta in build_effects(tx(**kw), cogs_for(kw)):
        out[account] = out.get(account, D(0)) + delta
    return out


def balanced_start():
    """A non-trivial opening state where Assets = Liabilities + Equity."""
    b = {a.value: D(0) for a in A}
    b.update(
        {
            A.CASH.value: D(1000),
            A.BANK.value: D(500),
            A.ACCOUNTS_RECEIVABLE.value: D(200),
            A.INVENTORY.value: D(300),
            A.ACCOUNTS_PAYABLE.value: D(100),
            A.LOANS.value: D(400),
            A.OWNER_CAPITAL.value: D(1500),  # assets 2000 - liabilities 500
        }
    )
    return b


class FakeDB:
    """Stands in for a session in validate_transaction (it only calls db.get)."""

    def __init__(self, business_exists=True):
        self.business_exists = business_exists

    def get(self, model, key):
        return object() if self.business_exists else None


# --------------------------------------------------------------------------- R1-R11
CASES = [
    ("Finance product sale", dict(transaction_type="product_sale", cost="20"), {A.REVENUE: 100, A.CASH: 100, A.COGS: 20, A.INVENTORY: -20}),
    ("Finance customer deposit", dict(transaction_type="customer_deposit", party_name="Sok"), {A.CASH: 100, A.CUSTOMER_DEPOSITS: 100}),
    ("Apply customer deposit", dict(transaction_type="deposit_application", payment_method=None, party_name="Sok"), {A.CUSTOMER_DEPOSITS: -100, A.ACCOUNTS_RECEIVABLE: -100}),
    ("Customer sales return", dict(transaction_type="sales_return", party_name="Sok", return_of_transaction_id=1, item_name="Rice", quantity="1", cost="20"), {A.SALES_RETURNS: 100, A.CASH: -100, A.INVENTORY: 20, A.COGS: -20}),
    ("Finance other income", dict(transaction_type="other_income", description="Grant"), {A.CASH: 100, A.OTHER_INCOME: 100}),
    ("Finance rent", dict(transaction_type="rent"), {A.RENT_EXPENSE: 100, A.CASH: -100}),
    ("Finance wages", dict(transaction_type="wages"), {A.WAGES_EXPENSE: 100, A.CASH: -100}),
    ("Finance utilities", dict(transaction_type="utilities"), {A.UTILITIES_EXPENSE: 100, A.CASH: -100}),
    ("Finance transport", dict(transaction_type="transport"), {A.TRANSPORT_EXPENSE: 100, A.CASH: -100}),
    ("Finance marketing", dict(transaction_type="marketing"), {A.MARKETING_EXPENSE: 100, A.CASH: -100}),
    ("Finance repairs", dict(transaction_type="repairs"), {A.REPAIRS_EXPENSE: 100, A.CASH: -100}),
    ("Finance licences", dict(transaction_type="fees_licences"), {A.LICENCES_EXPENSE: 100, A.CASH: -100}),
    ("Finance other cost", dict(transaction_type="other_cost", description="Insurance"), {A.OTHER_EXPENSE: 100, A.CASH: -100}),
    ("Finance stock materials", dict(transaction_type="stock_materials", item_name="Rice", quantity="10"), {A.INVENTORY: 100, A.CASH: -100}),
    ("Finance goods for resale", dict(transaction_type="goods_for_resale"), {A.COGS: 100, A.CASH: -100}),
    ("Finance goods for resale on credit", dict(transaction_type="goods_for_resale", amount_paid="0", party_name="Wholesaler"),
     {A.COGS: 100, A.ACCOUNTS_PAYABLE: 100}),
    ("Finance equipment", dict(transaction_type="equipment_purchase", asset_name="Van", useful_life_years=5), {A.FIXED_ASSETS: 100, A.CASH: -100}),
    ("Finance bank loan", dict(transaction_type="loan_received", lender="Bank", lender_type="bank_mfi", term_months=12), {A.SHORT_TERM_BANK_LOANS: 100, A.CASH: 100}),
    ("Finance long-term loan", dict(transaction_type="loan_received", lender="Family", lender_type="family_informal", term_months=24), {A.LONG_TERM_LOANS: 100, A.CASH: 100}),
    ("Finance owner capital", dict(transaction_type="owner_capital"), {A.OWNER_CAPITAL: 100, A.CASH: 100}),
    ("Finance income tax", dict(transaction_type="income_tax"), {A.INCOME_TAX_EXPENSE: 100, A.CASH: -100}),
    ("Finance owner drawings", dict(transaction_type="owner_drawings"), {A.OWNER_WITHDRAWAL: 100, A.CASH: -100}),
    ("R1 fully paid sale (cash)", dict(transaction_type="sale"), {A.REVENUE: 100, A.CASH: 100}),
    ("R1 fully paid sale (bank)", dict(transaction_type="sale", payment_method="bank"), {A.REVENUE: 100, A.BANK: 100}),
    ("R2 partially paid sale", dict(transaction_type="sale", amount_paid="40", party_name="Sok"),
     {A.REVENUE: 100, A.CASH: 40, A.ACCOUNTS_RECEIVABLE: 60}),
    ("R3 unpaid sale", dict(transaction_type="sale", amount_paid="0", party_name="Sok"),
     {A.REVENUE: 100, A.ACCOUNTS_RECEIVABLE: 100}),
    ("R4 customer payment", dict(transaction_type="customer_payment", party_name="Sok"),
     {A.CASH: 100, A.ACCOUNTS_RECEIVABLE: -100}),
    ("R5 expense paid", dict(transaction_type="operating_expense"), {A.OPERATING_EXPENSE: 100, A.CASH: -100}),
    ("R5 expense on credit", dict(transaction_type="operating_expense", amount_paid="0", party_name="Landlord"),
     {A.OPERATING_EXPENSE: 100, A.ACCOUNTS_PAYABLE: 100}),
    ("R5 expense part paid", dict(transaction_type="operating_expense", amount_paid="30", party_name="Landlord"),
     {A.OPERATING_EXPENSE: 100, A.CASH: -30, A.ACCOUNTS_PAYABLE: 70}),
    ("R6 inventory purchase paid", dict(transaction_type="inventory_purchase", item_name="Rice", quantity="10"),
     {A.INVENTORY: 100, A.CASH: -100}),
    ("R6 inventory purchase part paid", dict(transaction_type="inventory_purchase", item_name="Rice", quantity="10", amount_paid="60", party_name="Acme"),
     {A.INVENTORY: 100, A.CASH: -60, A.ACCOUNTS_PAYABLE: 40}),
    ("R7 inventory sold", dict(transaction_type="inventory_sold", payment_method=None, amount=None, item_name="Rice", quantity="10"),
     {A.COGS: 100, A.INVENTORY: -100}),
    ("R8 supplier payment", dict(transaction_type="supplier_payment", party_name="Acme"),
     {A.ACCOUNTS_PAYABLE: -100, A.CASH: -100}),
    ("R9 fixed asset paid", dict(transaction_type="fixed_asset_purchase", payment_method="bank"),
     {A.FIXED_ASSETS: 100, A.BANK: -100}),
    ("R9 fixed asset on credit", dict(transaction_type="fixed_asset_purchase", amount_paid="0", party_name="Acme"),
     {A.FIXED_ASSETS: 100, A.ACCOUNTS_PAYABLE: 100}),
    ("R10 informal short-term loan", dict(transaction_type="loan_received", lender="Aunt", lender_type="family_informal", term_months=6),
     {A.CASH: 100, A.SHORT_TERM_BORROWINGS: 100}),
    ("R10 loan principal repayment", dict(transaction_type="loan_repayment", loan_id=1, loan_account="short_term_bank_loans"),
     {A.CASH: -100, A.SHORT_TERM_BANK_LOANS: -100}),
    ("R10 long-term repayment from current portion",
     dict(transaction_type="loan_repayment", loan_id=1, loan_account="long_term_loans", interest_amount="10", current_portion_amount="60"),
     {A.CASH: -100, A.SHORT_TERM_BANK_LOANS: -60, A.LONG_TERM_LOANS: -30, A.INTEREST_EXPENSE: 10}),
    ("Supplier return refunded", dict(transaction_type="supplier_return", party_name="Acme", return_of_transaction_id=1, item_name="Rice", quantity="2"),
     {A.INVENTORY: -100, A.CASH: 100}),
    ("Supplier return credited", dict(transaction_type="supplier_return", payment_method=None, party_name="Acme", return_of_transaction_id=1, item_name="Rice", quantity="2"),
     {A.INVENTORY: -100, A.ACCOUNTS_PAYABLE: -100}),
    ("R10 loan interest payment", dict(transaction_type="loan_interest_payment"),
     {A.CASH: -100, A.INTEREST_EXPENSE: 100}),
    ("R11 owner contribution", dict(transaction_type="owner_contribution"), {A.CASH: 100, A.OWNER_CAPITAL: 100}),
    ("R11 owner withdrawal", dict(transaction_type="owner_withdrawal"), {A.CASH: -100, A.OWNER_WITHDRAWAL: 100}),
    ("R11 transfer cash to bank", dict(transaction_type="transfer", to_account="bank"), {A.CASH: -100, A.BANK: 100}),
    ("Inventory adjustment decrease", dict(transaction_type="inventory_adjustment", item_name="Rice", quantity="-5"),
     {A.INVENTORY: -100, A.COGS: 100}),
]


@pytest.mark.parametrize("name,kw,expected", CASES, ids=[c[0] for c in CASES])
def test_rule_effects(name, kw, expected):
    assert effects(**kw) == {account: D(value) for account, value in expected.items()}


def test_every_transaction_type_has_a_rule_case():
    assert {T(kw["transaction_type"]) for _, kw, _ in CASES} == set(T)


@pytest.mark.parametrize("name,kw,expected", CASES, ids=[c[0] for c in CASES])
def test_rule_keeps_accounting_equation_balanced(name, kw, expected):
    balances = balanced_start()
    assert check_equation(balances)
    for account, delta in build_effects(tx(**kw), cogs_for(kw)):
        balances[account.value] += delta
    assert check_equation(balances), f"{name} breaks Assets = Liabilities + Equity"


@pytest.mark.parametrize("name,kw,_expected", CASES, ids=[c[0] for c in CASES])
def test_every_transaction_journal_balances_debits_and_credits(name, kw, _expected):
    class JournalDB:
        def add(self, _entry):
            pass

        def flush(self):
            pass

    entry = record_journal_entry(
        JournalDB(),
        uuid.uuid4(),
        date.today(),
        build_effects(tx(**kw), cogs_for(kw)),
    )

    assert sum((line.debit for line in entry.lines), D(0)) == sum(
        (line.credit for line in entry.lines), D(0)
    ), name
    assert all(line.debit == 0 or line.credit == 0 for line in entry.lines), name


def test_check_equation_detects_imbalance():
    balances = balanced_start()
    balances[A.CASH.value] += D(1)
    assert not check_equation(balances)


def test_resolve_paid():
    sale = SimpleNamespace(transaction_type=T.SALE, amount=D(100), amount_paid=None)
    assert resolve_paid(sale) == D(100)  # omitted = fully paid
    sale.amount_paid = D(40)
    assert resolve_paid(sale) == D(40)
    payment = SimpleNamespace(transaction_type=T.CUSTOMER_PAYMENT, amount=D(100), amount_paid=None)
    assert resolve_paid(payment) is None


# --------------------------------------------------------------------------- schema rules
def test_valid_transactions_are_accepted():
    tx(transaction_type="sale", amount_paid="40", party_name="Sok")
    tx(transaction_type="inventory_sold", payment_method=None, amount=None, item_name="Rice", quantity="5")
    tx(transaction_type="inventory_purchase", item_name="Rice", quantity="5")
    tx(transaction_type="transfer", to_account="bank")


INVALID = [
    ("zero amount", dict(transaction_type="sale", amount="0")),
    ("negative amount", dict(transaction_type="sale", amount="-5")),
    ("three decimal places", dict(transaction_type="sale", amount="10.005")),
    ("future date", dict(transaction_type="sale", transaction_date=date.today() + timedelta(days=1))),
    ("missing payment method", dict(transaction_type="sale", payment_method=None)),
    ("unknown transaction type", dict(transaction_type="gift")),
    ("transfer without destination", dict(transaction_type="transfer")),
    ("transfer to same account", dict(transaction_type="transfer", to_account="cash")),
    ("to_account on a non-transfer", dict(transaction_type="sale", to_account="bank")),
    ("negative amount_paid", dict(transaction_type="sale", amount_paid="-1", party_name="Sok")),
    ("paid more than amount", dict(transaction_type="sale", amount_paid="150", party_name="Sok")),
    ("amount_paid on customer payment", dict(transaction_type="customer_payment", amount_paid="10", party_name="Sok")),
    ("credit sale without customer", dict(transaction_type="sale", amount_paid="40")),
    ("credit expense without supplier", dict(transaction_type="operating_expense", amount_paid="0")),
    ("customer payment without customer", dict(transaction_type="customer_payment")),
    ("supplier payment without supplier", dict(transaction_type="supplier_payment")),
    ("sale without amount", dict(transaction_type="sale", amount=None)),
    ("purchase without item name", dict(transaction_type="inventory_purchase", quantity="5")),
    ("purchase without quantity", dict(transaction_type="inventory_purchase", item_name="Rice")),
    ("zero quantity", dict(transaction_type="inventory_purchase", item_name="Rice", quantity="0")),
    ("inventory sold with a manual amount",
     dict(transaction_type="inventory_sold", payment_method=None, item_name="Rice", quantity="5")),
    ("inventory sold without quantity",
     dict(transaction_type="inventory_sold", payment_method=None, amount=None, item_name="Rice")),
    ("item_name on a sale", dict(transaction_type="sale", item_name="Rice")),
    ("quantity on a sale", dict(transaction_type="sale", quantity="5")),
]


@pytest.mark.parametrize("name,kw", INVALID, ids=[c[0] for c in INVALID])
def test_schema_rejects(name, kw):
    with pytest.raises(ValidationError):
        tx(**kw)


# --------------------------------------------------------------------------- validation service
def run_validation(monkeypatch, balances, business_exists=True, stock=None, party_balances=None, **kw):
    """stock = {"Rice": (quantity, total_cost)} describes the products on hand."""
    full = {a.value: D(0) for a in A}
    full.update({account.value: D(v) for account, v in balances.items()})
    items = {
        inventory.item_key(name): SimpleNamespace(item_name=name, quantity=D(q), total_cost=D(c))
        for name, (q, c) in (stock or {}).items()
    }
    monkeypatch.setattr(validation, "get_balances", lambda db, business_id: full)
    monkeypatch.setattr(inventory, "get_item", lambda db, business_id, name: items.get(inventory.item_key(name)))
    def get_party_balance(db, business_id, party_type, party_name):
        key = (party_type, inventory.item_key(party_name))
        if party_balances is not None and key in party_balances:
            return D(party_balances[key])
        account = A.ACCOUNTS_RECEIVABLE if party_type == "customer" else A.ACCOUNTS_PAYABLE
        return full[account.value]

    monkeypatch.setattr(validation.party_ledger, "get_party_balance", get_party_balance)
    validate_transaction(FakeDB(business_exists), uuid.uuid4(), tx(**kw))


REJECTED = [
    ("customer pays more than receivable", {A.ACCOUNTS_RECEIVABLE: 60},
     dict(transaction_type="customer_payment", party_name="Sok"), "accounts receivable"),
    ("supplier paid more than payable", {A.ACCOUNTS_PAYABLE: 60, A.CASH: 1000},
     dict(transaction_type="supplier_payment", party_name="Acme"), "accounts payable"),
    ("supplier payment with too little cash", {A.ACCOUNTS_PAYABLE: 500, A.CASH: 50},
     dict(transaction_type="supplier_payment", party_name="Acme"), "insufficient funds in cash"),
    ("expense bigger than cash", {A.CASH: 50},
     dict(transaction_type="operating_expense"), "insufficient funds in cash"),
    ("inventory purchase bigger than bank", {A.BANK: 10},
     dict(transaction_type="inventory_purchase", payment_method="bank", item_name="Rice", quantity="10"),
     "insufficient funds in bank"),
    ("fixed asset bigger than mobile wallet", {A.MOBILE_WALLET: 10},
     dict(transaction_type="fixed_asset_purchase", payment_method="mobile_wallet"), "insufficient funds in mobile wallet"),
    ("interest bigger than cash", {A.CASH: 5},
     dict(transaction_type="loan_interest_payment"), "insufficient funds in cash"),
    ("transfer bigger than source", {A.CASH: 50},
     dict(transaction_type="transfer", to_account="bank"), "insufficient funds in cash"),
    ("withdrawal bigger than cash", {A.CASH: 50},
     dict(transaction_type="owner_withdrawal"), "insufficient funds in cash"),
]


@pytest.mark.parametrize("name,balances,kw,expected", REJECTED, ids=[c[0] for c in REJECTED])
def test_validation_rejects(monkeypatch, name, balances, kw, expected):
    with pytest.raises(TransactionValidationError) as exc:
        run_validation(monkeypatch, balances, **kw)
    assert any(expected in e.lower() for e in exc.value.errors), exc.value.errors


ACCEPTED = [
    ("sale with empty books", {}, dict(transaction_type="sale")),
    ("credit sale with empty books", {}, dict(transaction_type="sale", amount_paid="0", party_name="Sok")),
    ("customer pays exactly the receivable", {A.ACCOUNTS_RECEIVABLE: 100},
     dict(transaction_type="customer_payment", party_name="Sok")),
    ("supplier paid exactly the payable", {A.ACCOUNTS_PAYABLE: 100, A.CASH: 100},
     dict(transaction_type="supplier_payment", party_name="Acme")),
    ("expense on credit with no cash", {},
     dict(transaction_type="operating_expense", amount_paid="0", party_name="Landlord")),
    ("fixed asset on credit with no cash", {},
     dict(transaction_type="fixed_asset_purchase", amount_paid="0", party_name="Acme")),
    ("inventory purchase on credit", {},
     dict(transaction_type="inventory_purchase", item_name="Rice", quantity="10", amount_paid="0", party_name="Acme")),
    ("loan received", {}, dict(transaction_type="loan_received", lender="ABA Bank", lender_type="bank_mfi", term_months=24)),
    ("owner contribution", {}, dict(transaction_type="owner_contribution")),
    ("transfer of exactly the balance", {A.CASH: 100}, dict(transaction_type="transfer", to_account="bank")),
]


@pytest.mark.parametrize("name,balances,kw", ACCEPTED, ids=[c[0] for c in ACCEPTED])
def test_validation_accepts(monkeypatch, name, balances, kw):
    run_validation(monkeypatch, balances, **kw)


def test_validation_reports_every_problem(monkeypatch):
    # Supplier payment exceeds BOTH the payable and the available cash.
    with pytest.raises(TransactionValidationError) as exc:
        run_validation(monkeypatch, {A.ACCOUNTS_PAYABLE: 10, A.CASH: 10},
                       transaction_type="supplier_payment", party_name="Acme")
    assert len(exc.value.errors) == 3
    assert any("'Acme'" in error for error in exc.value.errors)


def test_customer_payment_cannot_use_another_customers_receivable(monkeypatch):
    with pytest.raises(TransactionValidationError) as exc:
        run_validation(
            monkeypatch,
            {A.ACCOUNTS_RECEIVABLE: 100},
            party_balances={("customer", "sok"): D(25)},
            transaction_type="customer_payment",
            amount="50",
            party_name="Sok",
        )
    assert any("'Sok'" in error for error in exc.value.errors)


def test_supplier_payment_cannot_use_another_suppliers_payable(monkeypatch):
    with pytest.raises(TransactionValidationError) as exc:
        run_validation(
            monkeypatch,
            {A.ACCOUNTS_PAYABLE: 100, A.CASH: 100},
            party_balances={("supplier", "acme"): D(25)},
            transaction_type="supplier_payment",
            amount="50",
            party_name="Acme",
        )
    assert any("'Acme'" in error for error in exc.value.errors)


def test_validation_unknown_business(monkeypatch):
    with pytest.raises(BusinessNotFoundError):
        run_validation(monkeypatch, {}, business_exists=False, transaction_type="sale")


# --------------------------------------------------------------------------- R7 stock rules
SOLD = dict(transaction_type="inventory_sold", payment_method=None, amount=None, item_name="Rice", quantity="5")


def test_selling_an_item_with_no_stock_is_rejected(monkeypatch):
    with pytest.raises(TransactionValidationError) as exc:
        run_validation(monkeypatch, {A.INVENTORY: 100}, **SOLD)
    assert "no stock" in exc.value.errors[0].lower()


def test_selling_more_than_the_available_quantity_is_rejected(monkeypatch):
    with pytest.raises(TransactionValidationError) as exc:
        run_validation(monkeypatch, {A.INVENTORY: 100}, stock={"Rice": ("4", "40")}, **SOLD)
    assert "exceeds available quantity" in exc.value.errors[0].lower()


def test_selling_the_available_quantity_is_accepted(monkeypatch):
    run_validation(monkeypatch, {A.INVENTORY: 50}, stock={"Rice": ("5", "50")}, **SOLD)


def test_item_names_ignore_case_and_extra_spaces(monkeypatch):
    kw = dict(SOLD, item_name="  RICE ")
    run_validation(monkeypatch, {A.INVENTORY: 50}, stock={"rice": ("5", "50")}, **kw)


class StockDB:
    """In-memory stand-in for the session: keeps InventoryItem rows in a dict."""

    def __init__(self):
        self.items = {}
        self.loan = SimpleNamespace(
            id=1,
            lender="ABA Bank",
            account_name="short_term_bank_loans",
            outstanding_balance=D(500),
            current_portion=D(0),
        )

    def add(self, obj):
        if isinstance(obj, InventoryItem):
            self.items[obj.item_key] = obj

    def flush(self):
        pass

    def get(self, model, key):
        return object()

    def query(self, model):
        loan = self.loan
        return SimpleNamespace(filter=lambda *args: SimpleNamespace(first=lambda: loan))


def use_stock_db(monkeypatch):
    monkeypatch.setattr(
        inventory, "get_item", lambda db, business_id, name: db.items.get(inventory.item_key(name))
    )


def test_weighted_average_cost(monkeypatch):
    use_stock_db(monkeypatch)
    db, bid = StockDB(), uuid.uuid4()
    inventory.receive_stock(db, bid, "Rice", D(10), D(100))          # 10 units at 10
    item = inventory.receive_stock(db, bid, "rice", D(10), D(200))   # 10 units at 20, same product
    assert (item.quantity, item.total_cost) == (D(20), D(300))
    assert item.average_unit_cost == D(15)

    cogs = inventory.compute_cogs(item, D(5))
    assert cogs == D(75)  # 5 x 15
    inventory.issue_stock(item, D(5), cogs)
    assert (item.quantity, item.total_cost) == (D(15), D(225))

    cogs = inventory.compute_cogs(item, D(15))  # selling everything costs exactly what is left
    assert cogs == D(225)
    inventory.issue_stock(item, D(15), cogs)
    assert (item.quantity, item.total_cost) == (D(0), D(0))


def test_rounding_never_loses_or_invents_cents(monkeypatch):
    use_stock_db(monkeypatch)
    db, bid = StockDB(), uuid.uuid4()
    item = inventory.receive_stock(db, bid, "Sugar", D(3), D("100.00"))
    total = D(0)
    for _ in range(3):  # sell one unit at a time
        cogs = inventory.compute_cogs(item, D(1))
        inventory.issue_stock(item, D(1), cogs)
        total += cogs
    assert total == D("100.00")
    assert item.total_cost == 0


def test_untracked_value(monkeypatch):
    items = [SimpleNamespace(total_cost=D(300)), SimpleNamespace(total_cost=D(200))]
    monkeypatch.setattr(inventory, "list_items", lambda db, business_id: items)
    assert inventory.untracked_value(None, uuid.uuid4(), D(1000)) == D(500)


# --------------------------------------------------------------------------- applying balances
SCENARIO = [
    ("owner puts in 1000", dict(transaction_type="owner_contribution", amount="1000")),
    ("buy 40 units of rice for 400", dict(transaction_type="inventory_purchase", amount="400", item_name="Rice", quantity="40")),
    ("sale 300, 100 paid", dict(transaction_type="sale", amount="300", amount_paid="100", party_name="Sok")),
    ("sell 15 units of rice (cost 150)", dict(transaction_type="inventory_sold", amount=None, payment_method=None, item_name="Rice", quantity="15")),
    ("customer pays 200", dict(transaction_type="customer_payment", amount="200", party_name="Sok")),
    ("rent 50 on credit", dict(transaction_type="operating_expense", amount="50", amount_paid="0", party_name="Landlord")),
    ("pay landlord 50", dict(transaction_type="supplier_payment", amount="50", party_name="Landlord")),
    ("loan received 500", dict(transaction_type="loan_received", amount="500", payment_method="bank",
                               lender="ABA Bank", lender_type="bank_mfi", term_months=12)),
    ("interest 20", dict(transaction_type="loan_interest_payment", amount="20", payment_method="bank")),
    ("repay 100 principal", dict(transaction_type="loan_repayment", amount="100", payment_method="bank", loan_id=1)),
    ("return 2 rice units to supplier", dict(transaction_type="supplier_return", amount="20", item_name="Rice",
                                             quantity="2", party_name="Acme", return_of_transaction_id=1)),
    ("move 200 cash to bank", dict(transaction_type="transfer", amount="200", to_account="bank")),
    ("owner withdraws 100", dict(transaction_type="owner_withdrawal", amount="100")),
    ("buy 300 equipment", dict(transaction_type="fixed_asset_purchase", amount="300", payment_method="bank")),
    ("adjust 5 damaged rice units", dict(transaction_type="inventory_adjustment", amount="50", item_name="Rice", quantity="-5")),
]

EXPECTED_AFTER_SCENARIO = {
    A.CASH: 570, A.BANK: 280, A.MOBILE_WALLET: 0, A.ACCOUNTS_RECEIVABLE: 0,
    A.INVENTORY: 180, A.FIXED_ASSETS: 300, A.ACCOUNTS_PAYABLE: 0, A.SHORT_TERM_BANK_LOANS: 400,
    A.OWNER_CAPITAL: 1000, A.OWNER_WITHDRAWAL: 100, A.REVENUE: 300,
    A.COGS: 200, A.OPERATING_EXPENSE: 50, A.INTEREST_EXPENSE: 20,
}


def test_full_scenario_through_every_transaction_type(monkeypatch):
    rows = {a.value: SimpleNamespace(balance=D(0)) for a in A}
    monkeypatch.setattr(accounting, "ensure_balances", lambda db, business_id: rows)
    monkeypatch.setattr(
        validation, "get_balances", lambda db, business_id: {k: r.balance for k, r in rows.items()}
    )
    use_stock_db(monkeypatch)
    business_id = uuid.uuid4()
    db = StockDB()
    party_rows = {}

    def apply_party_delta(_db, _business_id, party_type, party_name, delta):
        key = (party_type, inventory.item_key(party_name))
        party_rows[key] = party_rows.get(key, D(0)) + delta

    monkeypatch.setattr(accounting.party_ledger, "apply_party_delta", apply_party_delta)
    monkeypatch.setattr(
        validation.party_ledger,
        "get_party_balance",
        lambda _db, _business_id, party_type, party_name: party_rows.get(
            (party_type, inventory.item_key(party_name)), D(0)
        ),
    )

    for label, kw in SCENARIO:
        data = tx(**kw)
        validate_transaction(db, business_id, data)
        apply_transaction(db, business_id, data)
        assert check_equation({k: r.balance for k, r in rows.items()}), f"equation broken after: {label}"

    for account, value in EXPECTED_AFTER_SCENARIO.items():
        assert rows[account.value].balance == D(value), account.value
    assert {T(kw["transaction_type"]) for _, kw in SCENARIO} <= set(T)

    # stock left after purchase, sale, and the 5-unit adjustment matches the inventory account
    rice = db.items["rice"]
    assert (rice.quantity, rice.total_cost) == (D(18), D(180))
    assert db.loan.outstanding_balance == D(400)
    assert rice.total_cost == rows[A.INVENTORY.value].balance
    assert party_rows[("customer", "sok")] == 0
    assert party_rows[("supplier", "landlord")] == 0


def test_apply_transaction_rejects_unbalanced_books(monkeypatch):
    rows = {a.value: SimpleNamespace(balance=D(0)) for a in A}
    rows[A.CASH.value].balance = D(50)  # cash with no matching capital -> already unbalanced
    monkeypatch.setattr(accounting, "ensure_balances", lambda db, business_id: rows)
    with pytest.raises(AccountingEquationError):
        apply_transaction(None, uuid.uuid4(), tx(transaction_type="sale"))


# --------------------------------------------------------------------------- opening position
class FakeQuery:
    def __init__(self, first=None):
        self._first = first

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return []

    def first(self):
        return self._first


class FakeSession:
    def __init__(self, position=None):
        self.position = position
        self.added = []

    def query(self, model):
        return FakeQuery(self.position if model is OpeningPosition else None)

    def add(self, obj):
        self.added.append(obj)

    def flush(self):
        pass


def test_opening_field_map_matches_the_model():
    missing = [f for f in OPENING_FIELD_MAP.values() if not hasattr(OpeningPosition, f)]
    assert not missing, (
        f"OPENING_FIELD_MAP in services/accounting.py uses names that OpeningPosition "
        f"does not have: {missing}. Change them to your real column names."
    )


def test_income_statement_uses_standard_accounting_totals(monkeypatch):
    rows = {
        A.REVENUE.value: SimpleNamespace(balance=D("1200.00")),
        A.COGS.value: SimpleNamespace(balance=D("600.00")),
        A.OPERATING_EXPENSE.value: SimpleNamespace(balance=D("250.00")),
        A.INTEREST_EXPENSE.value: SimpleNamespace(balance=D("50.00")),
    }
    monkeypatch.setattr(
        "app.services.financial_statements.ensure_balances",
        lambda db, business_id: rows,
    )

    statement = build_income_statement(None, uuid.uuid4())

    assert statement["revenue"] == D("1200.00")
    assert statement["cost_of_goods_sold"] == D("600.00")
    assert statement["gross_profit"] == D("600.00")
    assert statement["operating_expenses"] == D("250.00")
    assert statement["net_income"] == D("300.00")


def test_balance_sheet_uses_balances_and_equity(monkeypatch):
    rows = {
        A.CASH.value: SimpleNamespace(balance=D("500.00")),
        A.BANK.value: SimpleNamespace(balance=D("1500.00")),
        A.INVENTORY.value: SimpleNamespace(balance=D("750.00")),
        A.ACCOUNTS_PAYABLE.value: SimpleNamespace(balance=D("300.00")),
        A.LOANS.value: SimpleNamespace(balance=D("500.00")),
        A.OWNER_CAPITAL.value: SimpleNamespace(balance=D("1600.00")),
        A.OWNER_WITHDRAWAL.value: SimpleNamespace(balance=D("50.00")),
        A.REVENUE.value: SimpleNamespace(balance=D("900.00")),
        A.COGS.value: SimpleNamespace(balance=D("300.00")),
        A.OPERATING_EXPENSE.value: SimpleNamespace(balance=D("150.00")),
        A.INTEREST_EXPENSE.value: SimpleNamespace(balance=D("50.00")),
    }
    monkeypatch.setattr(
        "app.services.financial_statements.ensure_balances",
        lambda db, business_id: rows,
    )

    sheet = build_balance_sheet(None, uuid.uuid4())

    assert sheet["assets_total"] == D("2750.00")
    assert sheet["liabilities_total"] == D("800.00")
    assert sheet["equity_total"] == D("1950.00")
    assert sheet["balance_check"] is True


def test_cash_flow_statement_reports_cash_movement_categories(monkeypatch):
    txns = [
        SimpleNamespace(transaction_type="sale", amount=D("0"), amount_paid=D("600.00"), payment_method="cash"),
        SimpleNamespace(transaction_type="operating_expense", amount=D("200.00"), amount_paid=D("200.00"), payment_method="cash"),
        SimpleNamespace(transaction_type="fixed_asset_purchase", amount=D("500.00"), amount_paid=D("500.00"), payment_method="bank"),
        SimpleNamespace(transaction_type="loan_received", amount=D("400.00"), amount_paid=D("400.00"), payment_method="cash"),
        SimpleNamespace(transaction_type="owner_withdrawal", amount=D("100.00"), amount_paid=D("100.00"), payment_method="cash"),
    ]
    monkeypatch.setattr(
        "app.services.financial_statements.Transaction",
        SimpleNamespace(query=lambda *args, **kwargs: None),
    )
    monkeypatch.setattr(
        "app.services.financial_statements._list_transactions",
        lambda db, business_id, start_date=None, end_date=None: txns,
    )

    flow = build_cash_flow_statement(None, uuid.uuid4())

    assert flow["operating_activities"]["net"] == D("400.00")
    assert flow["investing_activities"]["net"] == D("-500.00")
    assert flow["financing_activities"]["net"] == D("300.00")
    assert flow["net_cash_change"] == D("200.00")


def test_journal_entries_use_balanced_chart_account_lines():
    class JournalDB:
        def __init__(self):
            self.entries = []

        def add(self, entry):
            self.entries.append(entry)

        def flush(self):
            pass

    db = JournalDB()
    entry = record_journal_entry(
        db,
        uuid.uuid4(),
        date.today(),
        [
            (A.CASH, D("40")),
            (A.ACCOUNTS_RECEIVABLE, D("60")),
            (A.REVENUE, D("100")),
            (A.COGS, D("20")),
            (A.INVENTORY, D("-20")),
        ],
        description="Credit sale",
    )
    assert sum((line.debit for line in entry.lines), D(0)) == D("120")
    assert sum((line.credit for line in entry.lines), D(0)) == D("120")
    assert {line.account_code for line in entry.lines} == {"1000", "1100", "4000", "5000", "1200"}


def test_journal_reversal_swaps_every_debit_and_credit():
    class JournalDB:
        def __init__(self):
            self.entries = []

        def add(self, entry):
            self.entries.append(entry)

        def flush(self):
            pass

    db = JournalDB()
    original = record_journal_entry(
        db,
        uuid.uuid4(),
        date.today(),
        [(A.CASH, D("100")), (A.OWNER_CAPITAL, D("100"))],
    )
    original.id = 42
    reversal = reverse_journal_entry(db, original, entry_date=date.today())
    assert reversal.reversal_of_id == 42
    assert [(line.account_name, line.debit, line.credit) for line in reversal.lines] == [
        (line.account_name, line.credit, line.debit) for line in original.lines
    ]


def test_balances_are_seeded_from_the_opening_position():
    values = {
        A.CASH: 1000, A.BANK: 500, A.INVENTORY: 300,
        A.ACCOUNTS_RECEIVABLE: 200, A.LOANS: 400, A.ACCOUNTS_PAYABLE: 100,
    }
    position = SimpleNamespace(
        **{OPENING_FIELD_MAP[a]: v for a, v in values.items()}, owners_equity=1500
    )
    rows = ensure_balances(FakeSession(position), uuid.uuid4())
    for account, value in values.items():
        if account == A.INVENTORY:
            continue
        assert rows[account.value].balance == D(value), account.value
    # Starting stock is counted as cost of goods on the first day, not kept as stock.
    assert rows[A.INVENTORY.value].balance == D(0)
    assert rows[A.COGS.value].balance == D(300)
    assert rows[A.OWNER_CAPITAL.value].balance == D(1500)  # assets 2000 - liabilities 500
    assert check_equation({k: r.balance for k, r in rows.items()})


def test_opening_position_rejects_inconsistent_equity():
    with pytest.raises(ValidationError, match=r"opening amounts must balance"):
        OpeningPositionCreate(
            entry_method="historical",
            cash="100",
            accounts_payable="20",
            owners_equity="70",
        )


def test_opening_position_rejects_negative_balances():
    with pytest.raises(ValidationError):
        OpeningPositionCreate(entry_method="historical", cash="-1")


def test_opening_party_allocations_must_match_control_balances():
    with pytest.raises(ValidationError, match="customer_receivables must add up"):
        OpeningPositionCreate(
            entry_method="historical",
            accounts_receivable="100",
            customer_receivables=[{"party_name": "Sok", "amount": "60"}],
        )


def test_balances_start_at_zero_without_an_opening_position():
    rows = ensure_balances(FakeSession(None), uuid.uuid4())
    assert all(r.balance == 0 for r in rows.values())
    assert len(rows) == len(list(A))

def test_derived_opening_capital_adds_back_drawings():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.api.business_routes import save_opening_position
    from app.database import Base
    from app.tables.business import Business

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    business = Business(
        business_name="Mid-year start",
        owner_name="Owner",
        contact="midyear@example.com",
        business_type="retail",
        location="Test",
        registration_status="unregistered",
        years_of_operation=1,
    )
    db.add(business)
    db.flush()
    try:
        saved = save_opening_position(
            db,
            business.id,
            OpeningPositionCreate(
                entry_method="historical",
                as_of_date=date(2026, 6, 30),
                cash="1000",
                revenue="600",
                rent_expense="100",
                owner_drawings="200",
            ),
        )
        # 1000 assets = capital + (600 - 100) profit - 200 drawings  ->  capital 700
        assert saved.owners_equity == D(700)
        assert check_equation(accounting.get_balances(db, business.id))
    finally:
        db.close()


def test_opening_retained_earnings_may_be_negative():
    position = OpeningPositionCreate(
        entry_method="historical",
        cash="100",
        retained_earnings="-50",
        owners_equity="150",
    )
    assert position.retained_earnings == D(-50)


def test_goods_for_resale_are_cost_when_bought_and_sales_need_no_cost():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.api.business_routes import save_opening_position
    from app.api.transaction_routes import create_transaction
    from app.database import Base
    from app.services.financial_statements import build_income_statement
    from app.tables.business import Business

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    business = Business(
        business_name="Corner shop",
        owner_name="Owner",
        contact="shop@example.com",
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
            OpeningPositionCreate(entry_method="start_fresh", as_of_date=date(2026, 1, 1), cash="500"),
        )
        db.commit()
        create_transaction(business.id, TransactionCreate(
            transaction_date=date(2026, 2, 1), transaction_type="goods_for_resale",
            amount="12", payment_method="cash",
        ), db, business)
        sale = create_transaction(business.id, TransactionCreate(
            transaction_date=date(2026, 2, 2), transaction_type="product_sale",
            amount="20", payment_method="cash",
        ), db, business)

        assert sale.cost is None  # the cost was already counted when the goods were bought
        income = build_income_statement(db, business.id)
        assert income["cost_of_goods_sold"] == D(12)
        assert income["gross_profit"] == D(8)
        assert accounting.get_balances(db, business.id)[A.INVENTORY.value] == D(0)
    finally:
        db.close()
