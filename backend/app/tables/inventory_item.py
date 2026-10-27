from decimal import Decimal

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class InventoryItem(Base):
    """Stock on hand for one product, valued at weighted average cost."""

    __tablename__ = "inventory_items"
    __table_args__ = (UniqueConstraint("business_id", "item_key", name="uq_business_item"),)

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    item_name = Column(String(120), nullable=False)
    item_key = Column(String(120), nullable=False)  # lower-case name, so "Rice" == "rice"
    quantity = Column(Numeric(14, 3), nullable=False, default=0)
    total_cost = Column(Numeric(14, 2), nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    @property
    def average_unit_cost(self) -> Decimal:
        if not self.quantity:
            return Decimal("0")
        return (self.total_cost / self.quantity).quantize(Decimal("0.0001"))