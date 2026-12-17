from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.processing_service import ProcessingError, ProcessingService
from processor.models import OCRLayout, OCRWord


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


class FakeActivityOCR:
    text = "Extrato Historico Pix enviado Uber Transporte R$ 10,03 11 dezembro 2026"

    def extract(self, image_bytes, *, image_format=None):
        return type("OCR", (), {"text": self.text})()

    def extract_layout(self, image_bytes):
        words = (
            OCRWord("11", 20, 120, 18, 15, 95), OCRWord("dezembro", 42, 120, 72, 15, 95),
            OCRWord("2026", 120, 120, 40, 15, 95),
            OCRWord("Uber", 30, 230, 45, 16, 95), OCRWord("20:14", 180, 230, 45, 16, 95),
            OCRWord("R$10,03", 500, 230, 70, 16, 95),
            OCRWord("Pix", 30, 380, 28, 16, 95), OCRWord("enviado", 65, 380, 55, 16, 95),
            OCRWord("19:06", 180, 380, 45, 16, 95), OCRWord("R$38,50", 500, 380, 70, 16, 95),
        )
        return OCRLayout(width=600, height=600, words=words)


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


def test_activity_processing_persists_purchases_not_transfers(tmp_path):
    image = tmp_path / "activity.jpg"
    image.write_bytes(b"local image")
    repo = FakeRepository({"_id": "activity-1", "content_type": "image/jpeg", "stored_path": str(image)})

    result = ProcessingService(repo, FakeActivityOCR()).process("activity-1")

    assert result["document_type"] == "bank_activity"
    assert result["expense_count"] == 1
    assert len(repo.expenses) == 1
    assert len(repo.payments) == 1
    assert {row["classification"] for row in result["activity_transactions"]} == {"expense", "transfer"}


def test_pdf_bank_statement_processing_saves_purchase_rows(tmp_path):
    pdf = tmp_path / "statement.pdf"
    pdf.write_bytes(b"%PDF fake fixture")
    text = """
    Extrato por período
    Período de 15/09/2026 a 15/12/2026
    DLUberRides SAO PAULO BR 17/09/2026 11 00 -R$ 9,95 R$ 252,01 -
    PIX enviado para pessoa 17/09/2026 12 00 -R$ 20,00 R$ 232,01 -
    """
    repo = FakeRepository({"_id": "pdf-statement", "content_type": "application/pdf", "stored_path": str(pdf)})

    result = ProcessingService(repo, FakeOCR(), pdf_text_extractor=lambda path: text).process("pdf-statement")

    assert result["document_type"] == "bank_statement_pdf"
    assert result["status"] == "processed"
    assert result["expense_count"] == 1
    assert len(repo.expenses) == 1
    rows = result["activity_transactions"]
    assert [row["classification"] for row in rows] == ["expense", "transfer"]


def test_pdf_without_embedded_text_records_ocr_required_state(tmp_path):
    pdf = tmp_path / "scanned.pdf"
    pdf.write_bytes(b"%PDF fake fixture")
    repo = FakeRepository({"_id": "pdf-1", "content_type": "application/pdf", "stored_path": str(pdf)})
    result = ProcessingService(repo, FakeOCR(), pdf_text_extractor=lambda path: "").process("pdf-1")
    assert result["status"] == "pending"
    assert result["reason"] == "pdf_text_not_found_ocr_required"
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
