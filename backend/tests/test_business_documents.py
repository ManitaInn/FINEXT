import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from app.api.business_routes import (
    delete_business_document,
    download_business_document,
    list_business_documents,
    upload_business_document,
)
from app.database import Base
from app.tables.business import Business
from app.tables.business_document import BusinessDocument, BusinessDocumentType
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def db_and_business():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    business = Business(
        business_name="Document test shop",
        owner_name="Test owner",
        contact="documents@example.com",
        business_type="retail",
        location="Phnom Penh",
        registration_status="registered",
        registration_number="REG-001",
        years_of_operation=1,
    )
    db.add(business)
    db.commit()
    try:
        yield db, business
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_business_document_upload_replace_download_and_delete(db_and_business):
    db, business = db_and_business
    document_type = BusinessDocumentType.CERTIFICATE_OF_INCORPORATION
    original = UploadFile(
        filename="incorporation.pdf",
        file=BytesIO(b"%PDF-1.7\nfirst"),
    )

    uploaded = asyncio.run(
        upload_business_document(document_type, original, business, db)
    )

    assert uploaded["filename"] == "incorporation.pdf"
    assert uploaded["content_type"] == "application/pdf"
    assert uploaded["size_bytes"] == len(b"%PDF-1.7\nfirst")
    assert len(list_business_documents(business, db)) == 1

    replacement = UploadFile(
        filename="../../tax certificate.png",
        file=BytesIO(b"\x89PNG\r\n\x1a\ncertificate"),
    )
    saved = asyncio.run(
        upload_business_document(document_type, replacement, business, db)
    )
    assert saved["filename"] == "tax certificate.png"
    assert saved["content_type"] == "image/png"
    assert db.query(BusinessDocument).filter_by(business_id=business.id).count() == 1

    response = download_business_document(document_type, business, db)
    assert response.body == b"\x89PNG\r\n\x1a\ncertificate"
    assert response.media_type == "image/png"
    assert response.headers["cache-control"] == "private, no-store"

    delete_business_document(document_type, business, db)
    assert list_business_documents(business, db) == []
    with pytest.raises(HTTPException) as error:
        download_business_document(document_type, business, db)
    assert error.value.status_code == 404


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("empty.pdf", b""),
        ("fake.pdf", b"this is not a pdf"),
        ("unknown.gif", b"GIF89a"),
    ],
)
def test_document_upload_rejects_empty_or_unsupported_file(db_and_business, filename, content):
    db, business = db_and_business
    upload = UploadFile(filename=filename, file=BytesIO(content))

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            upload_business_document(
                BusinessDocumentType.PATENT_TAX_CERTIFICATE,
                upload,
                business,
                db,
            )
        )
    assert error.value.status_code in {400, 415}
    assert list_business_documents(business, db) == []


def test_document_upload_rejects_file_over_limit(db_and_business):
    db, business = db_and_business
    from app.api.business_routes import MAX_BUSINESS_DOCUMENT_BYTES

    upload = UploadFile(
        filename="oversized.pdf",
        file=BytesIO(b"%PDF-" + b"x" * MAX_BUSINESS_DOCUMENT_BYTES),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            upload_business_document(
                BusinessDocumentType.PATENT_TAX_CERTIFICATE,
                upload,
                business,
                db,
            )
        )
    assert error.value.status_code == 413
    assert list_business_documents(business, db) == []


def test_business_profile_update_saves_tidied_details(db_and_business):
    from pydantic import ValidationError

    from app.api.business_routes import update_business_profile
    from app.schemas.business import BusinessProfileUpdate

    db, business = db_and_business
    update = BusinessProfileUpdate(
        business_name="  Sokha   Market ",
        owner_name="Sokha",
        contact="012 345 678",
        business_type="Retail",
        business_sub_type="  ",
        location="Kampot",
        registration_status="unregistered",
        registration_number="ABC-1",
        years_of_operation=4,
        main_products_services="Rice, oil",
    )
    saved = update_business_profile(update, business, db)

    db.refresh(business)
    assert saved.business_name == business.business_name == "Sokha Market"
    assert business.location == "Kampot"
    assert business.years_of_operation == 4
    assert business.business_sub_type is None
    assert business.registration_status == "unregistered"
    assert business.registration_number is None  # dropped when unregistered
    assert business.currency == "USD"  # untouched: it has its own setting

    with pytest.raises(ValidationError, match="business_name cannot be blank"):
        BusinessProfileUpdate(**{**update.model_dump(), "business_name": "   "})
