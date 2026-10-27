import enum

from sqlalchemy import Column, DateTime, ForeignKey, Integer, LargeBinary, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class BusinessDocumentType(str, enum.Enum):
    CERTIFICATE_OF_INCORPORATION = "certificate_of_incorporation"
    PATENT_TAX_CERTIFICATE = "patent_tax_certificate"


class BusinessDocument(Base):
    __tablename__ = "business_documents"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "document_type",
            name="uq_business_documents_business_type",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_type = Column(String(50), nullable=False)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(40), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    content = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
