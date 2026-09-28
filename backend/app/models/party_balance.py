from sqlalchemy import Column, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class PartyBalance(Base):
    __tablename__ = "party_balances"
    __table_args__ = (
        UniqueConstraint("business_id", "party_type", "party_key", name="uq_business_party_balance"),
    )

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    party_type = Column(String(20), nullable=False)
    party_name = Column(String(120), nullable=False)
    party_key = Column(String(120), nullable=False)
    opening_balance = Column(Numeric(14, 2), nullable=False, default=0)
    balance = Column(Numeric(14, 2), nullable=False, default=0)