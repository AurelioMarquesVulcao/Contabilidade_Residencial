from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from processor.normalize import normalize_receipt
from processor.ocr import TesseractOCR


class ProcessingError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class ProcessingRepository(Protocol):
    def get_upload(self, upload_id: str) -> dict | None: ...
    def get_document(self, key: str) -> dict | None: ...
    def save_document(self, document: dict) -> bool: ...
    def save_expense(self, expense: dict) -> None: ...
    def save_payment(self, payment: dict) -> None: ...


class ProcessingService:
    def __init__(self, repository: ProcessingRepository, ocr: Any = None):
        self.repository = repository
        self.ocr = ocr or TesseractOCR()

    def process(self, upload_id: str) -> dict:
        ensure_indexes = getattr(self.repository, "ensure_indexes", None)
        if ensure_indexes:
            ensure_indexes()
        upload = self.repository.get_upload(upload_id)
        if not upload:
            raise ProcessingError("Upload não encontrado.", 404)
        existing = self.repository.get_document(upload_id)
        if existing and existing.get("status") in {"pending", "unsupported"}:
            return existing
        content_type = upload.get("content_type", "")
        now = datetime.now(timezone.utc)
        if content_type == "application/pdf":
            doc = {"upload_id": upload_id, "idempotency_key": upload_id, "document_type": "pdf", "status": "pending", "reason": "pdf_ocr_unsupported", "created_at": now}
            self.repository.save_document(doc)
            return self.repository.get_document(upload_id) or doc
        if not content_type.startswith("image/"):
            raise ProcessingError("Tipo de upload não suportado.")
        path = Path(upload["stored_path"])
        if not path.is_file():
            raise ProcessingError("Arquivo salvo não encontrado.", 404)
        extracted = self.ocr.extract(path.read_bytes(), image_format=path.suffix.lstrip("."))
        candidate = normalize_receipt(extracted.text)
        key = candidate.idempotency_key
        prior = self.repository.get_document(key)
        if prior and prior.get("status") == "processed":
            return prior
        document = {
            "upload_id": upload_id, "idempotency_key": key,
            "document_type": candidate.document_type, "status": "processed",
            "merchant": candidate.merchant, "purchase_amount": str(candidate.purchase_amount) if candidate.purchase_amount is not None else None,
            "gross_amount": str(candidate.gross_amount) if candidate.gross_amount is not None else None,
            "discount_amount": str(candidate.discount_amount) if candidate.discount_amount is not None else None,
            "discount_validation": candidate.discount_validation,
            "currency": candidate.currency, "purchase_date": candidate.purchase_date,
            "invoice_number": candidate.invoice_number, "source_text": candidate.source_text,
            "warnings": list(candidate.warnings), "created_at": now,
        }
        self.repository.save_document(document)
        if candidate.purchase_amount is not None:
            self.repository.save_expense({"idempotency_key": key, "document_idempotency_key": key,
                "upload_id": upload_id, "merchant": candidate.merchant,
                "amount": str(candidate.purchase_amount), "currency": candidate.currency,
                "purchase_date": candidate.purchase_date, "created_at": now})
        for index, payment in enumerate(candidate.payments):
            self.repository.save_payment({"idempotency_key": f"{key}:{index}", "document_idempotency_key": key,
                "upload_id": upload_id, "method": payment.method,
                "amount": str(payment.amount) if payment.amount is not None else None,
                "raw_label": payment.raw_label, "created_at": now})
        return self.repository.get_document(key) or document
