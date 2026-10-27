from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class FixedAsset(Base):
    __tablename__ = "fixed_assets_register"

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    origin_transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=False, unique=True)
    asset_name = Column(String(120), nullable=False)
    cost = Column(Numeric(14, 2), nullable=False)
    useful_life_years = Column(Integer, nullable=False)
    purchase_date = Column(Date, nullable=False)
    accumulated_depreciation = Column(Numeric(14, 2), nullable=False, default=0)
    months_depreciated = Column(Integer, nullable=False, default=0)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
