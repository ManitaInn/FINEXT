from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.business_routes import save_opening_position
from app.database import get_db
from app.dependencies import require_business_access, require_completed_setup
from app.models.business import Business
from app.models.transaction import Transaction
from app.schemas.business import OpeningPositionCreate
from app.schemas.transaction import TransactionCreate
from app.services import inventory
from app.services.accounting import AccountingEquationError, apply_transaction, resolve_paid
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
            payload = transaction_payload(row, mapping, row_number, date_format)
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
            )
            db.add(transaction)
            db.flush()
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