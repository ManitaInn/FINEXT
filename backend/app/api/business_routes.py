import uuid
import re
from decimal import Decimal
from datetime import date
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_business_access
from app.tables.auth import BusinessMembership, User
from app.tables.business import Business
from app.tables.business_document import BusinessDocument, BusinessDocumentType
from app.tables.account_balance import AccountName
from app.tables.opening_position import OpeningPosition
from app.tables.party_balance import PartyBalance
from app.tables.loan import LoanRecord
from app.services.accounting import ensure_balances
from app.services.journal import record_journal_entry
from app.schemas.business import (
    BusinessCreate,
    BusinessOut,
    BusinessWorkspaceOut,
    OpeningPositionCreate,
    OpeningPositionOut,
    PartyOpeningBalance,
    BusinessFinancialSettingsUpdate,
    BusinessProfileUpdate,
    OpeningEquipmentLife,
)

router = APIRouter(prefix="/business", tags=["business"])
MAX_BUSINESS_DOCUMENT_BYTES = 10 * 1024 * 1024
DOCUMENT_SIGNATURES = {
    "application/pdf": b"%PDF-",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
}


def _safe_document_filename(filename: str | None) -> str:
    name = (filename or "document").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "_", name).strip(" .")
    name = name.replace('"', "_")
    if not name:
        name = "document"
    return name[:255]


def _detect_document_content_type(content: bytes) -> str | None:
    for content_type, signature in DOCUMENT_SIGNATURES.items():
        if content.startswith(signature):
            return content_type
    return None


@router.get("/{business_id}/documents")
def list_business_documents(
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    documents = (
        db.query(BusinessDocument)
        .filter(BusinessDocument.business_id == business.id)
        .order_by(BusinessDocument.document_type)
        .all()
    )
    return [
        {
            "document_type": document.document_type,
            "filename": document.filename,
            "content_type": document.content_type,
            "size_bytes": document.size_bytes,
            "uploaded_at": document.created_at,
            "updated_at": document.updated_at,
        }
        for document in documents
    ]


@router.put("/{business_id}/documents/{document_type}")
async def upload_business_document(
    document_type: BusinessDocumentType,
    file: UploadFile = File(...),
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    content = await file.read(MAX_BUSINESS_DOCUMENT_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded document is empty.")
    if len(content) > MAX_BUSINESS_DOCUMENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Documents must be 10 MB or smaller.",
        )

    content_type = _detect_document_content_type(content)
    if content_type is None:
        raise HTTPException(
            status_code=415,
            detail="Upload a PDF, JPEG, or PNG document.",
        )

    document = (
        db.query(BusinessDocument)
        .filter(
            BusinessDocument.business_id == business.id,
            BusinessDocument.document_type == document_type.value,
        )
        .first()
    )
    if document is None:
        document = BusinessDocument(
            business_id=business.id,
            document_type=document_type.value,
        )
        db.add(document)

    document.filename = _safe_document_filename(file.filename)
    document.content_type = content_type
    document.size_bytes = len(content)
    document.content = content
    db.commit()
    db.refresh(document)
    return {
        "document_type": document.document_type,
        "filename": document.filename,
        "content_type": document.content_type,
        "size_bytes": document.size_bytes,
        "uploaded_at": document.created_at,
        "updated_at": document.updated_at,
    }


@router.get("/{business_id}/documents/{document_type}/file")
def download_business_document(
    document_type: BusinessDocumentType,
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    document = (
        db.query(BusinessDocument)
        .filter(
            BusinessDocument.business_id == business.id,
            BusinessDocument.document_type == document_type.value,
        )
        .first()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Business document not found.")
    filename = _safe_document_filename(document.filename)
    return Response(
        content=document.content,
        media_type=document.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/{business_id}/documents/{document_type}", status_code=204)
def delete_business_document(
    document_type: BusinessDocumentType,
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    document = (
        db.query(BusinessDocument)
        .filter(
            BusinessDocument.business_id == business.id,
            BusinessDocument.document_type == document_type.value,
        )
        .first()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Business document not found.")
    db.delete(document)
    db.commit()


@router.get("/", response_model=list[BusinessWorkspaceOut])
def list_businesses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(Business, OpeningPosition.id)
        .join(BusinessMembership, BusinessMembership.business_id == Business.id)
        .outerjoin(OpeningPosition, OpeningPosition.business_id == Business.id)
        .filter(BusinessMembership.user_id == current_user.id)
        .order_by(Business.business_name)
        .all()
    )
    return [
        BusinessWorkspaceOut(
            **BusinessOut.model_validate(business).model_dump(),
            has_opening_position=opening_position_id is not None,
        )
        for business, opening_position_id in rows
    ]


def _opening_position_output(db: Session, position: OpeningPosition) -> OpeningPositionOut:
    rows = (
        db.query(PartyBalance)
        .filter(PartyBalance.business_id == position.business_id, PartyBalance.opening_balance > 0)
        .all()
    )
    response = OpeningPositionOut.model_validate(position)
    return response.model_copy(
        update={
            "customer_receivables": [
                PartyOpeningBalance(party_name=row.party_name, amount=row.opening_balance)
                for row in rows
                if row.party_type == "customer"
            ],
            "customer_deposit_balances": [
                PartyOpeningBalance(party_name=row.party_name, amount=row.opening_balance)
                for row in rows
                if row.party_type == "customer_deposit"
            ],
            "supplier_payables": [
                PartyOpeningBalance(party_name=row.party_name, amount=row.opening_balance)
                for row in rows
                if row.party_type == "supplier"
            ],
        }
    )


@router.post("/", response_model=BusinessOut)
def create_business(
    payload: BusinessCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    business = Business(**payload.model_dump())
    db.add(business)
    db.flush()
    db.add(BusinessMembership(user_id=current_user.id, business_id=business.id))
    db.commit()
    db.refresh(business)
    return business


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(business: Business = Depends(require_business_access)):
    return business


@router.patch("/{business_id}", response_model=BusinessOut)
def update_business_profile(
    payload: BusinessProfileUpdate,
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    for field, value in payload.model_dump().items():
        setattr(business, field, value)
    db.commit()
    db.refresh(business)
    return business


@router.patch("/{business_id}/opening-equipment")
def set_opening_equipment_life(
    payload: OpeningEquipmentLife,
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    """Record how long the starting equipment will last, so month-end can depreciate it."""
    position = db.query(OpeningPosition).filter(OpeningPosition.business_id == business.id).first()
    if position is None or not position.fixed_assets:
        raise HTTPException(status_code=404, detail="There is no starting equipment to set a lifespan for.")
    if position.opening_equipment_months_depreciated:
        raise HTTPException(status_code=409, detail="Depreciation has already been posted for the starting equipment.")
    position.fixed_assets_useful_life_years = payload.useful_life_years
    db.commit()
    return {"useful_life_years": position.fixed_assets_useful_life_years}


@router.patch("/{business_id}/financial-settings", response_model=BusinessOut)
def update_business_financial_settings(
    payload: BusinessFinancialSettingsUpdate,
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
):
    business.currency = payload.currency
    db.commit()
    db.refresh(business)
    return business


@router.post("/{business_id}/opening-position", response_model=OpeningPositionOut)
def create_opening_position(
    business_id: uuid.UUID,
    payload: OpeningPositionCreate,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_business_access),
):
    return save_opening_position(db, business_id, payload)


def save_opening_position(
    db: Session, business_id: uuid.UUID, payload: OpeningPositionCreate
) -> OpeningPositionOut:
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    existing = (
        db.query(OpeningPosition)
        .filter(OpeningPosition.business_id == business_id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400, detail="Opening position already set for this business"
        )

    allocations = payload.model_dump(
        include={"customer_receivables", "customer_deposit_balances", "supplier_payables"}
    )
    position_values = payload.model_dump(
        exclude=set(allocations)
    )
    if position_values["owners_equity"] is None:
        assets = sum(
            (
                position_values[field] or Decimal("0")
                for field in (
                    "cash",
                    "bank_balance",
                    "mobile_wallet_balance",
                    "inventory",
                    "prepaid_expenses",
                    "accounts_receivable",
                    "fixed_assets",
                    "other_long_term_assets",
                )
            ),
            Decimal("0"),
        )
        assets -= position_values["accumulated_depreciation"] or Decimal("0")
        liabilities = sum(
            (
                position_values[field] or Decimal("0")
                for field in (
                    "outstanding_loans",
                    "short_term_bank_loans",
                    "short_term_borrowings",
                    "long_term_loans",
                    "lease_obligations",
                    "accounts_payable",
                    "customer_deposits",
                    "accrued_expenses",
                    "taxes_payable",
                )
            ),
            Decimal("0"),
        )
        period_income = (
            (position_values["revenue"] or Decimal("0"))
            + (position_values["other_income"] or Decimal("0"))
            - sum(
                (
                    position_values[field] or Decimal("0")
                    for field in (
                        "cost_of_goods_sold", "wages_expense", "rent_expense",
                        "utilities_expense", "marketing_expense", "transport_expense",
                        "depreciation_expense", "other_operating_expenses",
                        "interest_expense", "income_tax_expense",
                    )
                ),
                Decimal("0"),
            )
            # Drawings reduce equity, so they come off the profit kept in the business.
            - (position_values["owner_drawings"] or Decimal("0"))
        )
        position_values["owners_equity"] = (
            assets
            - liabilities
            - (position_values["retained_earnings"] or Decimal("0"))
            - period_income
        )
    position = OpeningPosition(
        business_id=business_id,
        **position_values,
    )
    db.add(position)
    for account, amount, lender, lender_type, term_months in (
        (AccountName.LOANS, position.outstanding_loans, "Opening loan balance", None, None),
        (AccountName.SHORT_TERM_BANK_LOANS, position.short_term_bank_loans, "Opening bank loan", "bank_mfi", None),
        (AccountName.SHORT_TERM_BORROWINGS, position.short_term_borrowings, "Opening short-term borrowing", "family_informal", None),
        (AccountName.LONG_TERM_LOANS, position.long_term_loans, "Opening long-term loan", None,
         position.long_term_loans_term_months),
    ):
        if amount:
            db.add(
                LoanRecord(
                    business_id=business_id,
                    lender=lender,
                    lender_type=lender_type,
                    term_months=term_months,
                    account_name=account.value,
                    principal=amount,
                    outstanding_balance=amount,
                    start_date=position.as_of_date or date.today(),
                )
            )
    for party_type, field_name in (
        ("customer", "customer_receivables"),
        ("customer_deposit", "customer_deposit_balances"),
        ("supplier", "supplier_payables"),
    ):
        for allocation in allocations[field_name]:
            db.add(
                PartyBalance(
                    business_id=business_id,
                    party_type=party_type,
                    party_name=allocation["party_name"],
                    party_key=" ".join(allocation["party_name"].split()).casefold(),
                    opening_balance=allocation["amount"],
                    balance=allocation["amount"],
                )
            )
    db.flush()
    opening_balances = ensure_balances(db, business_id)
    opening_effects = [
        (AccountName(account), Decimal(str(row.balance)))
        for account, row in opening_balances.items()
        if row.balance
    ]
    if opening_effects:
        record_journal_entry(
            db,
            business_id,
            position.as_of_date or date.today(),
            opening_effects,
            description="Opening balances",
            source_type="opening_position",
        )
    db.commit()
    db.refresh(position)
    return _opening_position_output(db, position)


@router.get("/{business_id}/opening-position", response_model=OpeningPositionOut)
def get_opening_position(
    business_id: uuid.UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_business_access),
):
    position = (
        db.query(OpeningPosition)
        .filter(OpeningPosition.business_id == business_id)
        .first()
    )
    if not position:
        raise HTTPException(status_code=404, detail="Opening position not found")
    return _opening_position_output(db, position)
