import io
from contextlib import nullcontext

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.api import import_routes
from app.api.import_routes import router as import_router
from app.database import get_db
from app.dependencies import require_business_access, require_completed_setup
from app.services.validation import TransactionValidationError
from app.services.spreadsheet_import import (
    SpreadsheetImportError,
    opening_payload,
    read_sheet,
    suggest_mapping,
    transaction_payload,
    validate_mapping,
    OPENING_ALIASES,
    OPENING_ALLOWED_FIELDS,
    TRANSACTION_ALIASES,
    TRANSACTION_ALLOWED_FIELDS,
)


def test_csv_headers_with_nonstandard_names_are_suggested_and_mappable():
    headers, rows = read_sheet(
        "books.csv",
        b"Txn Date,Type of Transaction,Value,Account Used\n2026-09-01,Sale,25.00,Cash\n",
    )

    suggestions = suggest_mapping(headers, TRANSACTION_ALIASES)
    assert suggestions["transaction_date"] == "Txn Date"
    assert suggestions["transaction_type"] == "Type of Transaction"
    assert suggestions["amount"] == "Value"
    mapping = validate_mapping(
        headers,
        {"transaction_date": "Txn Date", "transaction_type": "Type of Transaction"},
        TRANSACTION_ALIASES,
        TRANSACTION_ALLOWED_FIELDS,
    )
    payload = transaction_payload(rows[0], mapping | {"amount": "Value", "payment_method": "Account Used"}, 2)
    assert payload.transaction_type.value == "sale"
    assert str(payload.amount) == "25.00"
    assert payload.payment_method.value == "cash"


def test_xlsx_reader_uses_active_sheet_and_excel_date_cells():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Date", "Type", "Amount", "Payment Method"])
    sheet.append([__import__("datetime").date(2026, 9, 1), "Operating Expense", 12.5, "cash"])
    buffer = io.BytesIO()
    workbook.save(buffer)

    headers, rows = read_sheet("transactions.xlsx", buffer.getvalue())
    mapping = {
        "transaction_date": "Date",
        "transaction_type": "Type",
        "amount": "Amount",
        "payment_method": "Payment Method",
    }
    payload = transaction_payload(rows[0], mapping, 2)
    assert payload.transaction_date.isoformat() == "2026-09-01"
    assert payload.transaction_type.value == "operating_expense"


def test_opening_sheet_can_repeat_totals_and_list_party_allocations():
    headers = ["Cash at hand", "Stock value", "Capital", "Client", "Amount due from customer"]
    rows = [
        dict(zip(headers, ["500.00", "100.00", "700.00", "Ari", "40.00"])),
        dict(zip(headers, ["500.00", "100.00", "700.00", "Bora", "60.00"])),
    ]
    mapping = validate_mapping(
        headers,
        {
            "cash": "Cash at hand",
            "inventory": "Stock value",
            "owners_equity": "Capital",
            "customer_name": "Client",
            "receivable_amount": "Amount due from customer",
        },
        OPENING_ALIASES,
        OPENING_ALLOWED_FIELDS,
    )

    payload = opening_payload(rows, mapping)
    assert payload.accounts_receivable == 100
    assert [item.party_name for item in payload.customer_receivables] == ["Ari", "Bora"]
    assert payload.owners_equity == 700


def test_sheet_rejects_duplicate_normalized_headers():
    with pytest.raises(SpreadsheetImportError, match="headers must be unique"):
        read_sheet("bad.csv", b"Date, date\n2026-09-01,2026-09-01\n")


def test_sheet_rejects_unsupported_extension():
    with pytest.raises(SpreadsheetImportError, match=".csv or .xlsx"):
        read_sheet("old.xls", b"content")


def test_transaction_dates_can_use_a_user_selected_format():
    payload = transaction_payload(
        {"Date": "28/09/2026", "Type": "Cash Sale", "Amount": "12", "Account": "Cash"},
        {
            "transaction_date": "Date",
            "transaction_type": "Type",
            "amount": "Amount",
            "payment_method": "Account",
        },
        2,
        "%d/%m/%Y",
    )
    assert payload.transaction_date.isoformat() == "2026-09-28"
    assert payload.transaction_type.value == "sale"


def test_mapping_rejects_using_one_column_for_multiple_fields():
    with pytest.raises(SpreadsheetImportError, match="only one field"):
        validate_mapping(
            ["Date", "Value"],
            {"transaction_date": "Date", "amount": "Value", "transaction_type": "Value"},
            TRANSACTION_ALIASES,
            TRANSACTION_ALLOWED_FIELDS,
        )


def test_import_preview_and_confirm_routes_are_registered():
    app = FastAPI()
    app.include_router(import_router)
    paths = app.openapi()["paths"]
    assert "/business/{business_id}/imports/opening-position/preview" in paths
    assert "/business/{business_id}/imports/opening-position/confirm" in paths
    assert "/business/{business_id}/imports/transactions/preview" in paths
    assert "/business/{business_id}/imports/transactions/confirm" in paths


def test_multipart_preview_endpoints_return_column_suggestions():
    class FakeDB:
        def get(self, model, key):
            return object()

        def begin_nested(self):
            return nullcontext()

    app = FastAPI()
    app.include_router(import_router)
    app.dependency_overrides[get_db] = lambda: FakeDB()
    app.dependency_overrides[require_business_access] = lambda: object()
    app.dependency_overrides[require_completed_setup] = lambda: object()
    client = TestClient(app)
    business_id = "178413aa-c522-4d3f-91a7-1cba0e54ab1f"

    opening = client.post(
        f"/business/{business_id}/imports/opening-position/preview",
        files={"file": ("balances.csv", b"Cash on hand\n100.00\n", "text/csv")},
    )
    transactions = client.post(
        f"/business/{business_id}/imports/transactions/preview",
        files={"file": ("history.csv", b"Txn Date,Type of Transaction\n2026-09-01,Sale\n", "text/csv")},
    )

    assert opening.status_code == 200, opening.text
    assert opening.json()["suggested_mapping"]["cash"] == "Cash on hand"
    assert transactions.status_code == 200, transactions.text
    assert transactions.json()["suggested_mapping"]["transaction_date"] == "Txn Date"


def test_transaction_import_confirmation_rolls_back_when_one_row_fails(monkeypatch):
    class FakeDB:
        committed = False
        rolled_back = False

        def begin_nested(self):
            return nullcontext()

        def get(self, model, key):
            return object()

        def query(self, _model):
            return self

        def filter(self, *_args):
            return self

        def order_by(self, *_args):
            return self

        def first(self):
            return None

        def add(self, row):
            pass

        def flush(self):
            pass

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    db = FakeDB()

    def validate(_db, _business_id, payload):
        if payload.amount == 13:
            raise TransactionValidationError(["rejected test row"])

    monkeypatch.setattr(import_routes, "validate_transaction", validate)
    monkeypatch.setattr(import_routes, "apply_transaction", lambda *_args: None)
    monkeypatch.setattr(import_routes, "record_journal_entry", lambda *_args, **_kwargs: None)
    app = FastAPI()
    app.include_router(import_router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_business_access] = lambda: object()
    app.dependency_overrides[require_completed_setup] = lambda: object()
    client = TestClient(app)
    response = client.post(
        "/business/178413aa-c522-4d3f-91a7-1cba0e54ab1f/imports/transactions/confirm",
        files={
            "file": (
                "history.csv",
                b"Date,Type,Amount,Account\n2026-09-01,owner contribution,10,Cash\n"
                b"2026-09-02,owner contribution,13,Cash\n",
                "text/csv",
            )
        },
        data={
            "column_mapping": (
                '{"transaction_date":"Date","transaction_type":"Type",'
                '"amount":"Amount","payment_method":"Account"}'
            )
        },
    )

    assert response.status_code == 422, response.text
    assert db.rolled_back
    assert not db.committed