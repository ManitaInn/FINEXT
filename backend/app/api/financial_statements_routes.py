from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.models.business import Business
from app.services.financial_statements import (
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
)

router = APIRouter(prefix="/business", tags=["financial-statements"])


@router.get("/{business_id}/financial-statements")
def get_financial_statements(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return {
        "income_statement": build_income_statement(db, business_id),
        "balance_sheet": build_balance_sheet(db, business_id),
        "cash_flow_statement": build_cash_flow_statement(db, business_id),
    }


@router.get("/{business_id}/financial-statements/income-statement")
def get_income_statement(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_income_statement(db, business_id)


@router.get("/{business_id}/financial-statements/balance-sheet")
def get_balance_sheet(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_balance_sheet(db, business_id)


@router.get("/{business_id}/financial-statements/cash-flow")
def get_cash_flow_statement(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_cash_flow_statement(db, business_id)
