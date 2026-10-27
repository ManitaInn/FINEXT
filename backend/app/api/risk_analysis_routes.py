from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.tables.business import Business
from app.services.risk_analysis import (
    build_loan_readiness_profile,
    build_loan_scenario,
    build_risk_analysis,
)

router = APIRouter(prefix="/business", tags=["risk-analysis"])


class LoanScenarioRequest(BaseModel):
    proposed_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    proposed_monthly_payment: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


@router.get("/{business_id}/risk-analysis")
def get_risk_analysis(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_risk_analysis(db, business_id)


@router.get("/{business_id}/financial-health")
def get_financial_health(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_risk_analysis(db, business_id)


@router.get("/{business_id}/loan-readiness")
def get_loan_readiness(
    business_id: UUID,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_loan_readiness_profile(db, business_id)


@router.post("/{business_id}/loan-readiness/scenario")
def assess_loan_scenario(
    business_id: UUID,
    payload: LoanScenarioRequest,
    db: Session = Depends(get_db),
    _business: Business = Depends(require_completed_setup),
):
    return build_loan_scenario(
        db,
        business_id,
        payload.proposed_amount,
        payload.proposed_monthly_payment,
    )
