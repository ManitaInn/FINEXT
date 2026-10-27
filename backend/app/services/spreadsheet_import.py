import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook
from pydantic import ValidationError

from app.schemas.business import OpeningInventoryItem, OpeningPositionCreate
from app.schemas.transaction import TransactionCreate

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 5000

OPENING_ALIASES = {
    "cash": ("cash", "cash balance", "cash on hand"),
    "bank_balance": ("bank", "bank balance", "cash at bank"),
    "mobile_wallet_balance": ("mobile wallet", "mobile wallet balance", "e-wallet"),
    "inventory": ("inventory", "stock", "inventory value", "stock value"),
    "prepaid_expenses": ("prepaid expenses", "prepayments"),
    "accounts_receivable": ("accounts receivable", "receivables", "ar", "customer balances"),
    "fixed_assets": ("fixed assets", "equipment", "property and equipment"),
    "accumulated_depreciation": ("accumulated depreciation",),
    "other_long_term_assets": ("other long-term assets",),
    "outstanding_loans": ("loans", "loan balance", "outstanding loans", "loan payable"),
    "short_term_bank_loans": ("short-term bank loans", "short term bank loans"),
    "short_term_borrowings": ("short-term borrowings", "short term borrowings"),
    "long_term_loans": ("long-term loans", "long term loans"),
    "long_term_loans_term_months": (
        "months left on long-term loans", "long-term loan months left", "long-term loan term", "long term loan term",
    ),
    "lease_obligations": ("lease obligations",),
    "accounts_payable": ("accounts payable", "payables", "ap", "supplier balances"),
    "customer_deposits": ("customer deposits", "customer advances"),
    "accrued_expenses": ("accrued expenses",),
    "taxes_payable": ("taxes payable",),
    "retained_earnings": ("retained earnings", "accumulated earnings"),
    "owners_equity": ("owners equity", "owner equity", "capital", "owners capital"),
    "as_of_date": ("as of date", "opening date", "date"),
    "customer_name": ("customer", "customer name", "debtor", "client"),
    "receivable_amount": ("receivable amount", "amount due from customer", "customer amount"),
    "deposit_customer_name": ("deposit customer", "customer with deposit"),
    "deposit_amount": ("deposit amount", "customer deposit amount"),
    "supplier_name": ("supplier", "supplier name", "creditor", "vendor"),
    "payable_amount": ("payable amount", "amount due to supplier", "supplier amount"),
    "item_name": ("item", "item name", "product", "product name"),
    "item_quantity": ("item quantity", "stock quantity", "quantity", "qty", "units"),
    "item_unit_cost": ("unit cost", "average cost", "cost per unit", "unit price"),
}

TRANSACTION_ALIASES = {
    "transaction_date": ("transaction date", "date", "txn date"),
    "transaction_type": ("transaction type", "type of transaction", "transaction category", "type", "category"),
    "amount": ("amount", "total", "value", "transaction amount"),
    "amount_paid": ("amount paid", "paid", "paid amount", "amount received"),
    "payment_method": ("payment method", "account", "paid through"),
    "to_account": ("to account", "destination account", "transfer to"),
    "item_name": ("item", "item name", "product", "product name"),
    "quantity": ("quantity", "qty", "units"),
    "party_name": ("party", "party name", "customer or supplier", "customer", "supplier"),
    "description": ("description", "note", "details", "memo"),
    "cost": ("cost of goods sold", "cost"),
    "asset_name": ("asset name", "equipment name"),
    "useful_life_years": ("useful life", "useful life years"),
    "lender": ("lender", "lender name"),
    "lender_type": ("lender type",),
    "term_months": ("loan term", "term months"),
    "interest_amount": ("interest", "interest part", "interest amount"),
    "loan_id": ("loan id", "loan record id"),
}

OPENING_NUMERIC_FIELDS = {
    "cash",
    "bank_balance",
    "mobile_wallet_balance",
    "inventory",
    "prepaid_expenses",
    "accounts_receivable",
    "fixed_assets",
    "accumulated_depreciation",
    "other_long_term_assets",
    "outstanding_loans",
    "short_term_bank_loans",
    "short_term_borrowings",
    "long_term_loans",
    "long_term_loans_term_months",
    "lease_obligations",
    "accounts_payable",
    "customer_deposits",
    "accrued_expenses",
    "taxes_payable",
    "retained_earnings",
    "owners_equity",
}
OPENING_ALLOWED_FIELDS = set(OPENING_ALIASES)
TRANSACTION_ALLOWED_FIELDS = set(TRANSACTION_ALIASES)


class SpreadsheetImportError(Exception):
    pass


def _header_key(value) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").strip().casefold()).strip()


def read_sheet(filename: str, content: bytes) -> tuple[list[str], list[dict]]:
    if len(content) > MAX_FILE_BYTES:
        raise SpreadsheetImportError("File exceeds the 10 MB upload limit")

    suffix = filename.rsplit(".", 1)[-1].casefold() if "." in filename else ""
    if suffix == "csv":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise SpreadsheetImportError("CSV must use UTF-8 encoding") from exc
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        values = list(csv.reader(io.StringIO(text), dialect))
    elif suffix == "xlsx":
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            worksheet = workbook.active
            values = [list(row) for row in worksheet.iter_rows(values_only=True)]
            workbook.close()
        except Exception as exc:
            raise SpreadsheetImportError("Could not read the Excel workbook") from exc
    else:
        raise SpreadsheetImportError("Upload a .csv or .xlsx file")

    values = [row for row in values if any(cell not in (None, "") for cell in row)]
    if len(values) < 2:
        raise SpreadsheetImportError("The sheet must contain a header row and at least one data row")
    if len(values) - 1 > MAX_ROWS:
        raise SpreadsheetImportError(f"Sheet exceeds the {MAX_ROWS}-row import limit")

    headers = [str(value).strip() if value is not None else "" for value in values[0]]
    if not any(headers):
        raise SpreadsheetImportError("The first row must contain column headers")
    if any(not header for header in headers):
        raise SpreadsheetImportError("Every column must have a header")
    if len({_header_key(header) for header in headers}) != len(headers):
        raise SpreadsheetImportError("Column headers must be unique")

    rows = []
    for values_row in values[1:]:
        padded = values_row + [None] * (len(headers) - len(values_row))
        rows.append(dict(zip(headers, padded)))
    return headers, rows


def parse_mapping(mapping_json: str | None) -> dict[str, str] | None:
    if not mapping_json:
        return None
    try:
        mapping = json.loads(mapping_json)
    except json.JSONDecodeError as exc:
        raise SpreadsheetImportError("column_mapping must be a JSON object") from exc
    if not isinstance(mapping, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in mapping.items()
    ):
        raise SpreadsheetImportError("column_mapping must map field names to column headers")
    return mapping


def suggest_mapping(headers: list[str], aliases: dict[str, tuple[str, ...]]) -> dict[str, str]:
    known = {_header_key(header): header for header in headers}
    suggestions = {}
    for field, candidates in aliases.items():
        for candidate in (field, *candidates):
            found = known.get(_header_key(candidate))
            if found is not None:
                suggestions[field] = found
                break
    return suggestions


def validate_mapping(
    headers: list[str],
    mapping: dict[str, str] | None,
    aliases: dict[str, tuple[str, ...]],
    allowed_fields: set[str],
) -> dict[str, str]:
    resolved = suggest_mapping(headers, aliases) if mapping is None else dict(mapping)
    unknown = set(resolved) - allowed_fields
    if unknown:
        raise SpreadsheetImportError(f"Unknown mapped fields: {', '.join(sorted(unknown))}")
    header_lookup = {_header_key(header): header for header in headers}
    for field, header in resolved.items():
        normalized = header_lookup.get(_header_key(header))
        if normalized is None:
            raise SpreadsheetImportError(f"Mapped column '{header}' for '{field}' was not found")
        resolved[field] = normalized
    if len({_header_key(header) for header in resolved.values()}) != len(resolved):
        raise SpreadsheetImportError("Each source column can map to only one field")
    return resolved


def _cell_text(value) -> str:
    return "" if value is None else str(value).strip()


def _decimal(value, field: str, row_number: int) -> Decimal:
    raw = _cell_text(value).replace(",", "").replace("$", "").strip()
    if not raw:
        raise SpreadsheetImportError(f"Row {row_number}: '{field}' is blank")
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise SpreadsheetImportError(f"Row {row_number}: '{field}' is not a valid number") from exc


def _parse_date(value, field: str, row_number: int, date_format: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = _cell_text(value)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        try:
            return datetime.strptime(raw, date_format).date()
        except ValueError as exc:
            raise SpreadsheetImportError(
                f"Row {row_number}: '{field}' does not match date format '{date_format}'"
            ) from exc


def opening_payload(
    rows: list[dict], mapping: dict[str, str], date_format: str = "%Y-%m-%d"
) -> OpeningPositionCreate:
    summary_fields = OPENING_NUMERIC_FIELDS | {"as_of_date"}
    summary_values = {}
    for field in summary_fields.intersection(mapping):
        populated = [
            (index + 2, row[mapping[field]])
            for index, row in enumerate(rows)
            if _cell_text(row.get(mapping[field]))
        ]
        if not populated:
            continue
        parsed = [
            _parse_date(value, field, row_number, date_format)
            if field == "as_of_date"
            else _decimal(value, field, row_number)
            for row_number, value in populated
        ]
        if len(set(parsed)) > 1:
            raise SpreadsheetImportError(
                f"Opening balance '{field}' must have one consistent value across sheet rows"
            )
        summary_values[field] = parsed[0]

    customers = _party_allocations(rows, mapping, "customer_name", "receivable_amount")
    deposits = _party_allocations(rows, mapping, "deposit_customer_name", "deposit_amount")
    suppliers = _party_allocations(rows, mapping, "supplier_name", "payable_amount")
    inventory_items = _opening_inventory_items(rows, mapping)
    if "accounts_receivable" not in summary_values and customers:
        summary_values["accounts_receivable"] = sum(
            (item["amount"] for item in customers), Decimal("0")
        )
    if "customer_deposits" not in summary_values and deposits:
        summary_values["customer_deposits"] = sum(
            (item["amount"] for item in deposits), Decimal("0")
        )
    if "accounts_payable" not in summary_values and suppliers:
        summary_values["accounts_payable"] = sum(
            (item["amount"] for item in suppliers), Decimal("0")
        )
    if not OPENING_NUMERIC_FIELDS.intersection(summary_values) and not customers and not deposits and not suppliers and not inventory_items:
        raise SpreadsheetImportError("Map at least one opening balance column before importing")
    if "inventory" not in summary_values and inventory_items:
        summary_values["inventory"] = sum(
            (item.quantity * item.unit_cost for item in inventory_items), Decimal("0")
        ).quantize(Decimal("0.01"))

    try:
        return OpeningPositionCreate(
            entry_method="import",
            **summary_values,
            customer_receivables=customers,
            customer_deposit_balances=deposits,
            supplier_payables=suppliers,
            opening_inventory_items=inventory_items,
        )
    except ValidationError as exc:
        messages = "; ".join(error.get("msg", "Invalid opening position") for error in exc.errors())
        raise SpreadsheetImportError(messages) from exc


def _opening_inventory_items(rows: list[dict], mapping: dict[str, str]) -> list[OpeningInventoryItem]:
    fields = ("item_name", "item_quantity", "item_unit_cost")
    mapped = [field in mapping for field in fields]
    if not any(mapped):
        return []
    if not all(mapped):
        raise SpreadsheetImportError(
            "Map 'item_name', 'item_quantity', and 'item_unit_cost' together to import named inventory"
        )

    result = []
    for row_number, row in enumerate(rows, start=2):
        name = _cell_text(row.get(mapping["item_name"]))
        raw_quantity = _cell_text(row.get(mapping["item_quantity"]))
        raw_unit_cost = _cell_text(row.get(mapping["item_unit_cost"]))
        if not name and not raw_quantity and not raw_unit_cost:
            continue
        if not name or not raw_quantity or not raw_unit_cost:
            raise SpreadsheetImportError(
                f"Row {row_number}: item name, quantity, and unit cost are required together"
            )
        result.append(
            OpeningInventoryItem(
                item_name=name,
                quantity=_decimal(row[mapping["item_quantity"]], "item_quantity", row_number),
                unit_cost=_decimal(row[mapping["item_unit_cost"]], "item_unit_cost", row_number),
            )
        )
    return result


def _party_allocations(
    rows: list[dict], mapping: dict[str, str], name_field: str, amount_field: str
) -> list[dict]:
    if (name_field in mapping) != (amount_field in mapping):
        raise SpreadsheetImportError(
            f"Map both '{name_field}' and '{amount_field}' to import named balances"
        )
    if name_field not in mapping:
        return []

    result = []
    for index, row in enumerate(rows, start=2):
        name = _cell_text(row.get(mapping[name_field]))
        raw_amount = _cell_text(row.get(mapping[amount_field]))
        if not name and not raw_amount:
            continue
        if not name or not raw_amount:
            raise SpreadsheetImportError(
                f"Row {index}: both '{name_field}' and '{amount_field}' are required"
            )
        result.append(
            {"party_name": name, "amount": _decimal(raw_amount, amount_field, index)}
        )
    return result


def transaction_payload(
    row: dict,
    mapping: dict[str, str],
    row_number: int,
    date_format: str = "%Y-%m-%d",
) -> TransactionCreate:
    values = {
        field: row.get(header)
        for field, header in mapping.items()
        if field in TRANSACTION_ALLOWED_FIELDS
    }
    for field in ("transaction_date",):
        if field in values and _cell_text(values[field]):
            values[field] = _parse_date(values[field], field, row_number, date_format)
    for field in ("amount", "amount_paid", "quantity", "cost", "interest_amount"):
        if field in values:
            values[field] = None if not _cell_text(values[field]) else _decimal(
                values[field], field, row_number
            )
    for field in ("useful_life_years", "term_months", "loan_id"):
        if field in values:
            raw = _cell_text(values[field])
            if raw:
                try:
                    values[field] = int(raw)
                except ValueError as exc:
                    raise SpreadsheetImportError(
                        f"Row {row_number}: '{field}' is not a valid whole number"
                    ) from exc
            else:
                values[field] = None
    for field in ("transaction_type", "payment_method", "to_account"):
        if field in values:
            raw = _header_key(values[field]).replace(" ", "_")
            raw = {
                "sales": "sale",
                "cash_sale": "sale",
                "expense": "operating_expense",
                "operating_cost": "operating_expense",
                "customer_receipt": "customer_payment",
                "customer_receipt_payment": "customer_payment",
                "purchase_of_inventory": "inventory_purchase",
                "inventory_sale": "inventory_sold",
                "goods_sold": "inventory_sold",
                "supplier_payment": "supplier_payment",
                "purchase_of_fixed_asset": "fixed_asset_purchase",
                "loan_received": "loan_received",
                "owner_investment": "owner_contribution",
                "capital_contribution": "owner_contribution",
                "owner_drawing": "owner_withdrawal",
                "internal_transfer": "transfer",
                "sales_revenue": "product_sale",
                "customer_advance": "customer_deposit",
                "other_money_in": "other_income",
                "stock_and_materials": "stock_materials",
                "equipment_or_vehicle": "equipment_purchase",
                "owner_drawings": "owner_drawings",
                "money_put_into_business": "owner_capital",
                "mobile_money": "mobile_wallet",
                "ewallet": "mobile_wallet",
                "bank_transfer": "bank",
            }.get(raw, raw)
            if raw:
                values[field] = raw
    for field in ("item_name", "party_name", "description", "asset_name", "lender", "lender_type"):
        if field in values:
            values[field] = _cell_text(values[field]) or None
    if values.get("lender_type"):
        values["lender_type"] = _header_key(values["lender_type"]).replace(" ", "_")
    try:
        return TransactionCreate.model_validate(values)
    except ValidationError as exc:
        raise SpreadsheetImportError(f"Row {row_number}: {exc}") from exc