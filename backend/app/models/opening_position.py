import uuid
from sqlalchemy import Column, Numeric, ForeignKey, DateTime, String, Date
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database import Base


class OpeningPosition(Base):
    __tablename__ = "opening_positions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)

    # how the position was established: "start_fresh" | "historical" | "import"
    entry_method = Column(String, nullable=False)
    as_of_date = Column(Date, nullable=True)

    # null = the user didn't provide it (different from a real zero)
    cash = Column(Numeric(14, 2), nullable=True)
    bank_balance = Column(Numeric(14, 2), nullable=True)
    mobile_wallet_balance = Column(Numeric(14, 2), nullable=True)
    inventory = Column(Numeric(14, 2), nullable=True)
    accounts_receivable = Column(Numeric(14, 2), nullable=True)
    fixed_assets = Column(Numeric(14, 2), nullable=True)
    outstanding_loans = Column(Numeric(14, 2), nullable=True)
    accounts_payable = Column(Numeric(14, 2), nullable=True)
    owners_equity = Column(Numeric(14, 2), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())