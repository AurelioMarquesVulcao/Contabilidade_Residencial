from datetime import datetime, timezone
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

from processor.bank_activity import detect_activity_type, parse_activity_transactions
from processor.bank_statement_pdf import (
    PDFTextExtractionError,
    extract_pdf_text,
    is_bank_statement_pdf,
    parse_bank_statement_pdf,
    statement_fingerprint,
)
from processor.normalize import normalize_receipt
from processor.ocr import TesseractOCR
from processor.fiscal_receipt import fiscal_crop, image_as_png, parse_fiscal_receipt
from .records_api.category_service import classify_merchant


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
    CLASSIFIER_VERSION = 5

    def __init__(self, repository: ProcessingRepository, ocr: Any = None, pdf_text_extractor: Any = None):
        self.repository = repository
        self.ocr = ocr or TesseractOCR()
        self.pdf_text_extractor = pdf_text_extractor or extract_pdf_text

    def process(self, upload_id: str) -> dict:
        ensure_indexes = getattr(self.repository, "ensure_indexes", None)
        if ensure_indexes:
            ensure_indexes()
        upload = self.repository.get_upload(upload_id)
        if not upload:
            raise ProcessingError("Upload não encontrado.", 404)
        get_by_upload = getattr(self.repository, "get_document_by_upload", None)
        existing = get_by_upload(upload_id) if get_by_upload else None
        if existing and existing.get("classifier_version") == self.CLASSIFIER_VERSION:
            return existing
        content_type = upload.get("content_type", "")
        now = datetime.now(timezone.utc)
        if content_type == "application/pdf":
            path = Path(upload["stored_path"])
            if not path.is_file():
                raise ProcessingError("Arquivo salvo não encontrado.", 404)
            try:
                text = self.pdf_text_extractor(path)
            except PDFTextExtractionError as exc:
                raise ProcessingError(str(exc), 422) from exc
            if not text.strip():
                doc = {"upload_id": upload_id, "idempotency_key": upload_id, "document_type": "pdf", "status": "pending", "classifier_version": self.CLASSIFIER_VERSION, "reason": "pdf_text_not_found_ocr_required", "created_at": now}
                self.repository.save_document(doc)
                return self.repository.get_document(upload_id) or doc
            if not is_bank_statement_pdf(text):
                doc = {"upload_id": upload_id, "idempotency_key": upload_id, "document_type": "pdf", "status": "pending", "classifier_version": self.CLASSIFIER_VERSION, "reason": "pdf_type_not_supported_yet", "created_at": now}
                self.repository.save_document(doc)
                return self.repository.get_document(upload_id) or doc
            key = statement_fingerprint(text)
            prior = self.repository.get_document(key)
            if prior and prior.get("status") == "processed" and prior.get("classifier_version") == self.CLASSIFIER_VERSION:
                return prior
            transactions = parse_bank_statement_pdf(text)
            activity_doc = {
                "upload_id": upload_id,
                "idempotency_key": key,
                "document_type": "bank_statement_pdf",
                "status": "processed" if transactions else "pending",
                "classifier_version": self.CLASSIFIER_VERSION,
                "merchant": None,
                "purchase_amount": None,
                "gross_amount": None,
                "discount_amount": None,
                "discount_validation": None,
                "purchase_date": None,
                "activity_transactions": [transaction.to_document() for transaction in transactions],
                "expense_count": sum(transaction.classification in {"expense", "refund"} for transaction in transactions),
                "pending_count": sum(transaction.classification in {"review", "transfer", "income", "card_bill"} for transaction in transactions),
                "currency": "BRL",
                "source_text": text,
                "warnings": [] if transactions else ["transacoes_nao_identificadas"],
                "created_at": now,
            }
            self.repository.save_document(activity_doc)
            for transaction in transactions:
                if transaction.classification not in {"expense", "refund"} or not transaction.date or not transaction.time or not transaction.merchant:
                    continue
                amount = Decimal(transaction.amount)
                self.repository.save_expense({
                    "idempotency_key": transaction.idempotency_key,
                    "document_idempotency_key": key,
                    "source_document_key": key,
                    "upload_id": upload_id,
                    "merchant": transaction.merchant,
                    "amount": str(amount),
                    "currency": "BRL",
                    "purchase_date": transaction.date,
                    "purchase_time": transaction.time,
                    "transaction_type": transaction.classification,
                    "created_at": now,
                })
                self.repository.save_payment({
                    "idempotency_key": f"{transaction.idempotency_key}:0",
                    "document_idempotency_key": transaction.idempotency_key,
                    "upload_id": upload_id,
                    "method": "reembolso" if transaction.classification == "refund" else "debito",
                    "amount": str(amount),
                    "raw_label": transaction.description,
                    "created_at": now,
                })
            return activity_doc
        if not content_type.startswith("image/"):
            raise ProcessingError("Tipo de upload não suportado.")
        path = Path(upload["stored_path"])
        if not path.is_file():
            raise ProcessingError("Arquivo salvo não encontrado.", 404)
        image_data = path.read_bytes()
        if content_type in {"image/heic", "image/heif"}:
            try:
                image_data = image_as_png(image_data)
            except (ValueError, OSError) as exc:
                raise ProcessingError("Não foi possível abrir a imagem HEIC.", 422) from exc
        extracted = self.ocr.extract(image_data, image_format=path.suffix.lstrip("."))
        candidate = normalize_receipt(extracted.text)
        fiscal = None
        layout_reader = getattr(self.ocr, "extract_layout", None)
        if layout_reader:
            try:
                normalized_image = image_as_png(image_data)
                crop = fiscal_crop(normalized_image, layout_reader(normalized_image))
                if crop:
                    extracted = self.ocr.extract(crop, image_format="png")
                    candidate = normalize_receipt(extracted.text)
            except (ValueError, OSError, subprocess.SubprocessError, RuntimeError):
                pass
        fiscal = parse_fiscal_receipt(extracted.text)
        if fiscal and fiscal.get("cnpj") and fiscal.get("date") and fiscal.get("time"):
            lookup = getattr(self.repository, "get_fiscal_document", None)
            duplicate = lookup(fiscal["fingerprint"]) if lookup else None
            if duplicate and duplicate.get("upload_id") != upload_id:
                return duplicate
        key = (existing.get("idempotency_key") if existing and fiscal else None) or candidate.idempotency_key
        prior = self.repository.get_document(key)
        if prior and prior.get("status") == "processed" and prior.get("classifier_version") == self.CLASSIFIER_VERSION:
            return prior
        activity_type = None if fiscal else detect_activity_type(extracted.text)
        if activity_type:
            layout = layout_reader(image_data) if layout_reader else None
            transactions = parse_activity_transactions(
                layout, activity_type=activity_type, default_year=now.year
            ) if layout else []
            activity_doc = {
                "upload_id": upload_id,
                "idempotency_key": key,
                "document_type": activity_type,
                "status": "processed",
                "classifier_version": self.CLASSIFIER_VERSION,
                "merchant": None,
                "purchase_amount": None,
                "gross_amount": None,
                "discount_amount": None,
                "discount_validation": None,
                "purchase_date": None,
                "activity_transactions": [transaction.to_document() for transaction in transactions],
                "expense_count": sum(transaction.classification in {"expense", "refund"} for transaction in transactions),
                "pending_count": sum(transaction.classification in {"review", "transfer", "income", "card_bill", "failed", "supporting_uber_activity"} for transaction in transactions),
                "currency": "BRL",
                "source_text": extracted.text,
                "warnings": [] if transactions else ["transacoes_nao_identificadas"],
                "created_at": now,
            }
            self.repository.save_document(activity_doc)
            for transaction in transactions:
                if transaction.classification not in {"expense", "refund"} or not transaction.date or not transaction.time or not transaction.merchant:
                    continue
                amount = Decimal(transaction.amount)
                if transaction.classification == "refund":
                    amount = -abs(amount)
                expense = {
                    "idempotency_key": transaction.idempotency_key,
                    "document_idempotency_key": key,
                    "source_document_key": key,
                    "upload_id": upload_id,
                    "merchant": transaction.merchant,
                    "amount": str(amount),
                    "currency": "BRL",
                    "purchase_date": transaction.date,
                    "purchase_time": transaction.time,
                    "transaction_type": transaction.classification,
                    "created_at": now,
                }
                self.repository.save_expense(expense)
                self.repository.save_payment({
                    "idempotency_key": f"{transaction.idempotency_key}:0",
                    "document_idempotency_key": transaction.idempotency_key,
                    "upload_id": upload_id,
                    "method": "reembolso" if transaction.classification == "refund" else transaction.payment_method or "debito",
                    "amount": str(amount),
                    "raw_label": transaction.description,
                    "created_at": now,
                })
            return activity_doc
        purchase_amount = fiscal.get("total") if fiscal else (
            str(candidate.purchase_amount) if candidate.purchase_amount is not None else None)
        purchase_date = fiscal.get("date") if fiscal and fiscal.get("date") else candidate.purchase_date
        merchant = fiscal.get("company") if fiscal and fiscal.get("company") else candidate.merchant
        document = {
            "upload_id": upload_id, "idempotency_key": key,
            "document_type": "nota_fiscal" if fiscal else candidate.document_type, "status": "processed",
            "classifier_version": self.CLASSIFIER_VERSION,
            "merchant": merchant, "purchase_amount": purchase_amount,
            "gross_amount": str(candidate.gross_amount) if candidate.gross_amount is not None else None,
            "discount_amount": str(candidate.discount_amount) if candidate.discount_amount is not None else None,
            "discount_validation": candidate.discount_validation,
            "currency": candidate.currency, "purchase_date": purchase_date,
            "invoice_number": fiscal.get("number") if fiscal else candidate.invoice_number, "source_text": candidate.source_text,
            "warnings": list(candidate.warnings), "created_at": now,
        }
        if fiscal:
            document["fiscal_receipt"] = fiscal
            if not fiscal["items_validated"]:
                document["warnings"].append("itens_fiscais_aguardando_revisao")
        self.repository.save_document(document)
        if purchase_amount is not None:
            self.repository.save_expense({"idempotency_key": key, "document_idempotency_key": key,
                "upload_id": upload_id, "merchant": merchant,
                "amount": purchase_amount, "currency": candidate.currency,
                "purchase_date": purchase_date, "created_at": now,
                **({"purchase_time": fiscal.get("time"), "address": fiscal.get("address"),
                    "cnpj": fiscal.get("cnpj"), "category": classify_merchant(merchant)} if fiscal else {})})
            update = getattr(self.repository, "update_fiscal_expense", None)
            if fiscal and update:
                update(key, {"merchant": merchant, "amount": purchase_amount, "purchase_date": purchase_date,
                             "purchase_time": fiscal.get("time"), "address": fiscal.get("address"),
                             "cnpj": fiscal.get("cnpj"), "category": classify_merchant(merchant)})
        for index, payment in enumerate(candidate.payments):
            self.repository.save_payment({"idempotency_key": f"{key}:{index}", "document_idempotency_key": key,
                "upload_id": upload_id, "method": payment.method,
                "amount": str(payment.amount) if payment.amount is not None else None,
                "raw_label": payment.raw_label, "created_at": now})
        return self.repository.get_document(key) or document
