from datetime import date, timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.tables.business import Business
from app.services.financial_statements import (
    build_template_statements,
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
)

router = APIRouter(prefix="/business", tags=["financial-statements"])


def _whole_months(start: date, end: date) -> int | None:
    """Number of calendar months from the 1st of a month to a month end, else None."""
    if start.day != 1 or (end + timedelta(days=1)).day != 1:
        return None
    return (end.year - start.year) * 12 + end.month - start.month + 1


@router.get("/{business_id}/financial-statements")
def get_financial_statements(
    business_id: UUID,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    prior_start_date: Optional[date] = None,
    prior_end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    dates = (start_date, end_date, prior_start_date, prior_end_date)
    if any(value is not None for value in dates):
        if any(value is None for value in dates):
            raise HTTPException(
                status_code=422,
                detail="Provide start_date, end_date, prior_start_date, and prior_end_date together.",
            )
        if start_date > end_date or prior_start_date > prior_end_date:
            raise HTTPException(status_code=422, detail="Statement period start dates must not be after their end dates.")
        if prior_end_date + timedelta(days=1) != start_date:
            raise HTTPException(
                status_code=422,
                detail="Prior period must end the day before the current period starts.",
            )
        same_months = _whole_months(start_date, end_date)
        if not (
            end_date - start_date == prior_end_date - prior_start_date
            or (same_months is not None and same_months == _whole_months(prior_start_date, prior_end_date))
        ):
            raise HTTPException(
                status_code=422,
                detail="Current and prior periods must be the same length: the same number of days, "
                "or the same number of whole calendar months.",
            )
        return {
            "business": {
                "business_name": _business.business_name,
                "currency": _business.currency,
            },
            **build_template_statements(
                db,
                business_id,
                start_date,
                end_date,
                prior_start_date,
                prior_end_date,
            ),
        }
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
