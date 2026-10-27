import uuid
from sqlalchemy import Column, String, Integer, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from datetime import date

from app.database import Base

class Business(Base):
    __tablename__ = "businesses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_name = Column(String, nullable=False)
    owner_name = Column(String, nullable=False)
    contact = Column(String, nullable=False)  # phone or email
    business_type = Column(String, nullable=False)
    business_sub_type = Column(String, nullable=True)
    location = Column(String, nullable=False)
    registration_status = Column(String, nullable=False, default="unregistered")
    registration_number = Column(String, nullable=True)
    years_of_operation = Column(Integer, nullable=False)
    main_products_services = Column(String, nullable=True)
    currency = Column(String(3), nullable=False, default="USD")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
