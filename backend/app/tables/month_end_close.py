from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, JSON, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class MonthEndClose(Base):
    __tablename__ = "month_end_closes"
    __table_args__ = (
        UniqueConstraint("business_id", "period", name="uq_business_month_end_period"),
    )

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    period = Column(Date, nullable=False)
    journal_entry_id = Column(Integer, ForeignKey("journal_entries.id"), nullable=True, unique=True)
    details = Column(JSON, nullable=False, default=dict)
    closed_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
