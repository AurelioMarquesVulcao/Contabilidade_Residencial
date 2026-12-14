from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.processing_service import ProcessingError, ProcessingService


class FakeRepository:
    def __init__(self, upload):
        self.upload = upload
        self.documents, self.expenses, self.payments = {}, {}, {}

    def get_upload(self, upload_id):
        return self.upload if self.upload and self.upload["_id"] == upload_id else None

    def get_document(self, key):
        return self.documents.get(key)

    def save_document(self, document):
        self.documents.setdefault(document["idempotency_key"], document)
        return True

    def save_expense(self, item):
        self.expenses.setdefault(item["idempotency_key"], item)

    def save_payment(self, item):
        self.payments.setdefault(item["idempotency_key"], item)


class FakeOCR:
    def extract(self, image_bytes, *, image_format=None):
        assert image_bytes == b"local image"
        return type("OCR", (), {"text": "Mercado Bom\nSUBTOTAL R$ 55,00\nDESCONTO R$ 5,00\nTOTAL A PAGAR R$ 50,00\nPIX R$ 50,00"})()


def test_image_ocr_saves_one_expense_and_associated_payment(tmp_path):
    image = tmp_path / "receipt.jpg"
    image.write_bytes(b"local image")
    repo = FakeRepository({"_id": "up-1", "content_type": "image/jpeg", "stored_path": str(image)})
    service = ProcessingService(repo, FakeOCR())

    first = service.process("up-1")
    second = service.process("up-1")

    assert first["status"] == second["status"] == "processed"
    assert len(repo.documents) == len(repo.expenses) == len(repo.payments) == 1
    document = next(iter(repo.documents.values()))
    expense = next(iter(repo.expenses.values()))
    payment = next(iter(repo.payments.values()))
    assert expense["amount"] == payment["amount"] == "50.00"
    assert document["gross_amount"] == "55.00"
    assert document["discount_amount"] == "5.00"
    assert document["discount_validation"] is True
    assert payment["document_idempotency_key"] == expense["idempotency_key"]


def test_pdf_records_explicit_pending_state_without_ocr():
    repo = FakeRepository({"_id": "pdf-1", "content_type": "application/pdf"})
    result = ProcessingService(repo, FakeOCR()).process("pdf-1")
    assert result["status"] == "pending"
    assert result["reason"] == "pdf_ocr_unsupported"
    assert not repo.expenses


def test_missing_upload_is_404_semantic():
    with pytest.raises(ProcessingError) as error:
        ProcessingService(FakeRepository(None), FakeOCR()).process("missing")
    assert error.value.status_code == 404


def test_processing_endpoint(tmp_path):
    image = tmp_path / "receipt.jpg"
    image.write_bytes(b"local image")
    upload_repo = type("Uploads", (), {"create": lambda self, metadata: None})()
    app = create_app(repository=upload_repo, processing_repository=FakeRepository({
        "_id": "up-2", "content_type": "image/jpeg", "stored_path": str(image)
    }), storage_dir=tmp_path)
    app.state.processing_service = ProcessingService(app.state.processing_service.repository, FakeOCR())
    response = TestClient(app).post("/api/processing/up-2")
    assert response.status_code == 200
    assert response.json()["status"] == "processed"
