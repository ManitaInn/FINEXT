from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class LoanRecord(Base):
    __tablename__ = "loans"

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    origin_transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True, unique=True)
    lender = Column(String(120), nullable=False)
    lender_type = Column(String(30), nullable=True)
    term_months = Column(Integer, nullable=True)
    account_name = Column(String(40), nullable=False)
    principal = Column(Numeric(14, 2), nullable=False)
    outstanding_balance = Column(Numeric(14, 2), nullable=False)
    # Part of a long-term (2600) loan moved to 2400 because it falls due within 12 months.
    current_portion = Column(Numeric(14, 2), nullable=False, default=0)
    start_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
