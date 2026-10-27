from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.business_routes import save_opening_position
from app.database import get_db
from app.dependencies import require_business_access, require_completed_setup
from app.models.business import Business
from app.models.account_balance import AccountName as A
from app.models.fixed_asset import FixedAsset
from app.models.loan import LoanRecord
from app.models.month_end_close import MonthEndClose
from app.models.transaction import Transaction
from app.schemas.business import OpeningPositionCreate
from app.schemas.transaction import TransactionCreate
from app.services import inventory
from app.services.accounting import (
    AccountingEquationError,
    apply_transaction,
    build_effects,
    get_balances,
    resolve_loan_account,
    resolve_paid,
)
from app.services.journal import record_journal_entry
from app.services.spreadsheet_import import (
    OPENING_ALIASES,
    OPENING_ALLOWED_FIELDS,
    TRANSACTION_ALIASES,
    TRANSACTION_ALLOWED_FIELDS,
    SpreadsheetImportError,
    opening_payload,
    parse_mapping,
    read_sheet,
    suggest_mapping,
    transaction_payload,
    validate_mapping,
)
from app.services.validation import (
    BusinessNotFoundError,
    TransactionValidationError,
    validate_transaction,
)

router = APIRouter(prefix="/business", tags=["imports"])


def _preview_file_info(headers: list[str], rows: list[dict], mapping, aliases):
    return {
        "headers": headers,
        "suggested_mapping": suggest_mapping(headers, aliases),
        "mapping": mapping,
        "row_count": len(rows),
        "sample_rows": rows[:5],
    }


async def _read_upload(upload: UploadFile):
    try:
        return read_sheet(upload.filename or "", await upload.read(10 * 1024 * 1024 + 1))
    except SpreadsheetImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _resolve_mapping(headers, mapping_json, aliases, allowed_fields):
    try:
        mapping = parse_mapping(mapping_json)
        resolved = validate_mapping(headers, mapping, aliases, allowed_fields)
        return mapping, resolved
    except SpreadsheetImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _opening_payload(rows, mapping, date_format) -> OpeningPositionCreate:
    try:
        return opening_payload(rows, mapping, date_format)
    except SpreadsheetImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{business_id}/imports/opening-position/preview")
async def preview_opening_position_import(
    business_id: UUID,
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    date_format: str = Form(default="%Y-%m-%d"),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_business_access),
):
    
    if db.get(Business, business_id) is None:
        raise HTTPException(status_code=404, detail=f"Business {business_id} not found")
    headers, rows = await _read_upload(file)
    mapping, resolved = _resolve_mapping(
        headers, column_mapping, OPENING_ALIASES, OPENING_ALLOWED_FIELDS
    )
    response = _preview_file_info(headers, rows, resolved, OPENING_ALIASES)
    if mapping is not None:
        response["normalized_opening_position"] = _opening_payload(
            rows, resolved, date_format
        ).model_dump(mode="json")
    return response


@router.post("/{business_id}/imports/opening-position/confirm")
async def confirm_opening_position_import(
    business_id: UUID,
    file: UploadFile = File(...),
    column_mapping: str = Form(...),
    date_format: str = Form(default="%Y-%m-%d"),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_business_access),
):
    headers, rows = await _read_upload(file)
    _, mapping = _resolve_mapping(
        headers, column_mapping, OPENING_ALIASES, OPENING_ALLOWED_FIELDS
    )
    payload = _opening_payload(rows, mapping, date_format)
    try:
        result = save_opening_position(db, business_id, payload)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return {"imported": True, "opening_position": result}


def _run_transaction_import(
    db: Session, business_id: UUID, rows: list[dict], mapping: dict, date_format: str
):
    if db.get(Business, business_id) is None:
        raise HTTPException(status_code=404, detail=f"Business {business_id} not found")

    errors = []
    imported_rows = []
    for row_number, row in enumerate(rows, start=2):
        try:
            with db.begin_nested():
                payload = transaction_payload(row, mapping, row_number, date_format)
                latest_close = (
                    db.query(MonthEndClose.period)
                    .filter(MonthEndClose.business_id == business_id)
                    .order_by(MonthEndClose.period.desc())
                    .first()
                )
                if latest_close is not None:
                    closed_through = date(
                        latest_close.period.year,
                        latest_close.period.month,
                        monthrange(latest_close.period.year, latest_close.period.month)[1],
                    )
                    if payload.transaction_date <= closed_through:
                        raise ValueError(
                            f"Transaction date is in a closed period (through {closed_through})."
                        )
                if payload.transaction_type.value == "loan_received":
                    payload.loan_account = resolve_loan_account(
                        payload.lender_type, payload.term_months
                    ).value
                elif payload.transaction_type.value == "loan_repayment":
                    loan = (
                        db.query(LoanRecord)
                        .filter(
                            LoanRecord.business_id == business_id,
                            LoanRecord.id == payload.loan_id,
                        )
                        .first()
                        if payload.loan_id is not None
                        else None
                    )
                    if payload.loan_id is not None and loan is None:
                        raise ValueError("Loan record was not found for this business")
                    payload.loan_account = loan.account_name if loan else A.LOANS.value
                if payload.transaction_type.value == "product_sale":
                    if payload.item_name:
                        item = inventory.get_item(db, business_id, payload.item_name)
                        if item is not None and payload.quantity is not None and payload.quantity <= item.quantity:
                            tracked_cost = inventory.compute_cogs(item, payload.quantity)
                            if payload.cost is not None and payload.cost != tracked_cost:
                                raise ValueError(
                                    f"Tracked product cost must equal weighted-average cost ({tracked_cost})."
                                )
                            payload.cost = tracked_cost
                    elif payload.cost is None:
                        balances = get_balances(db, business_id)
                        sales = balances[A.REVENUE.value] - balances[A.SALES_RETURNS.value]
                        cogs_history = balances[A.COGS.value]
                        if sales <= 0 or cogs_history <= 0:
                            raise ValueError(
                                "Enter a cost estimate; there is not enough sales and cost history."
                            )
                        payload.cost = (
                            payload.amount * cogs_history / sales
                        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                validate_transaction(db, business_id, payload)
                cogs = apply_transaction(db, business_id, payload)
                transaction = Transaction(
                    business_id=business_id,
                    transaction_date=payload.transaction_date,
                    transaction_type=payload.transaction_type.value,
                    amount=payload.amount if payload.amount is not None else cogs,
                    amount_paid=resolve_paid(payload),
                    payment_method=payload.payment_method.value if payload.payment_method else None,
                    to_account=payload.to_account.value if payload.to_account else None,
                    item_name=inventory.clean_name(payload.item_name) if payload.item_name else None,
                    quantity=payload.quantity,
                    party_name=(payload.party_name or "").strip() or None,
                    description=payload.description,
                    cost=payload.cost,
                    asset_name=(payload.asset_name or "").strip() or None,
                    useful_life_years=payload.useful_life_years,
                    lender=(payload.lender or "").strip() or None,
                    lender_type=payload.lender_type,
                    term_months=payload.term_months,
                    interest_amount=payload.interest_amount,
                    loan_id=payload.loan_id,
                    loan_account=payload.loan_account,
                )
                db.add(transaction)
                db.flush()
                if payload.transaction_type.value == "loan_received":
                    db.add(
                        LoanRecord(
                            business_id=business_id,
                            origin_transaction_id=transaction.id,
                            lender=(payload.lender or "Legacy loan").strip(),
                            lender_type=payload.lender_type,
                            term_months=payload.term_months,
                            account_name=payload.loan_account or A.LOANS.value,
                            principal=payload.amount,
                            outstanding_balance=payload.amount,
                            start_date=payload.transaction_date,
                        )
                    )
                if payload.transaction_type.value == "equipment_purchase":
                    db.add(
                        FixedAsset(
                            business_id=business_id,
                            origin_transaction_id=transaction.id,
                            asset_name=(payload.asset_name or "").strip(),
                            cost=payload.amount,
                            useful_life_years=payload.useful_life_years,
                            purchase_date=payload.transaction_date,
                        )
                    )
                record_journal_entry(
                    db,
                    business_id,
                    transaction.transaction_date,
                    build_effects(payload, cogs),
                    description=transaction.description,
                    transaction_id=transaction.id,
                )
                imported_rows.append({"row": row_number, "transaction_id": transaction.id})
        except (SpreadsheetImportError, TransactionValidationError, ValueError) as exc:
            detail = exc.errors if isinstance(exc, TransactionValidationError) else str(exc)
            errors.append({"row": row_number, "errors": detail if isinstance(detail, list) else [detail]})
        except AccountingEquationError as exc:
            db.rollback()
            raise HTTPException(status_code=500, detail=f"Row {row_number}: {exc}") from exc

    return imported_rows, errors


@router.post("/{business_id}/imports/transactions/preview")
async def preview_transaction_import(
    business_id: UUID,
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    date_format: str = Form(default="%Y-%m-%d"),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    if db.get(Business, business_id) is None:
        raise HTTPException(status_code=404, detail=f"Business {business_id} not found")
    headers, rows = await _read_upload(file)
    mapping_json, mapping = _resolve_mapping(
        headers, column_mapping, TRANSACTION_ALIASES, TRANSACTION_ALLOWED_FIELDS
    )
    response = _preview_file_info(headers, rows, mapping, TRANSACTION_ALIASES)
    if mapping_json is not None:
        if not {"transaction_date", "transaction_type"}.issubset(mapping):
            raise HTTPException(
                status_code=422,
                detail="Map at least transaction_date and transaction_type before previewing rows",
            )
        try:
            imported_rows, errors = _run_transaction_import(
                db, business_id, rows, mapping, date_format
            )
            response["valid_rows"] = len(imported_rows)
            response["errors"] = errors
        finally:
            db.rollback()
    return response


@router.post("/{business_id}/imports/transactions/confirm")
async def confirm_transaction_import(
    business_id: UUID,
    file: UploadFile = File(...),
    column_mapping: str = Form(...),
    date_format: str = Form(default="%Y-%m-%d"),
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    headers, rows = await _read_upload(file)
    _, mapping = _resolve_mapping(
        headers, column_mapping, TRANSACTION_ALIASES, TRANSACTION_ALLOWED_FIELDS
    )
    if not {"transaction_date", "transaction_type"}.issubset(mapping):
        raise HTTPException(
            status_code=422,
            detail="Map at least transaction_date and transaction_type before confirming",
        )

    try:
        imported_rows, errors = _run_transaction_import(
            db, business_id, rows, mapping, date_format
        )
        if errors:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"message": "No rows were imported", "row_errors": errors},
            )
        db.commit()
        return {"imported": True, "count": len(imported_rows)}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise