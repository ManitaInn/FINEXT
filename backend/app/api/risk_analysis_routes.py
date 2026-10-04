from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_completed_setup
from app.models.business import Business
from app.services.risk_analysis import build_loan_readiness_profile, build_risk_analysis

router = APIRouter(prefix="/business", tags=["risk-analysis"])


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
