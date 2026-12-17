from typing import Any


class MongoProcessingRepository:
    """Idempotent persistence adapter for processed uploads."""

    def __init__(self, uploads: Any, documents: Any, expenses: Any, payments: Any) -> None:
        self.uploads, self.documents = uploads, documents
        self.expenses, self.payments = expenses, payments
        self._indexes_ready = False

    def ensure_indexes(self) -> None:
        if self._indexes_ready:
            return
        self.documents.create_index("idempotency_key", unique=True)
        self.documents.create_index("fiscal_receipt.fingerprint", sparse=True)
        self.expenses.create_index("idempotency_key", unique=True)
        self.payments.create_index("idempotency_key", unique=True)
        self._indexes_ready = True

    def get_upload(self, upload_id: str):
        return self.uploads.find_one({"_id": upload_id})

    def get_document(self, key: str):
        document = self.documents.find_one({"idempotency_key": key})
        if document is not None:
            # Mongo's ObjectId is an internal storage detail, not an API value.
            document.pop("_id", None)
        return document

    def get_document_by_upload(self, upload_id: str):
        document = self.documents.find_one({"upload_id": upload_id})
        if document is not None:
            document.pop("_id", None)
        return document

    def save_document(self, document: dict) -> bool:
        result = self.documents.update_one({"idempotency_key": document["idempotency_key"]}, {"$set": document}, upsert=True)
        return bool(result.upserted_id)

    def save_expense(self, expense: dict) -> None:
        self.expenses.update_one({"idempotency_key": expense["idempotency_key"]}, {"$setOnInsert": expense}, upsert=True)

    def save_payment(self, payment: dict) -> None:
        self.payments.update_one({"idempotency_key": payment["idempotency_key"]}, {"$setOnInsert": payment}, upsert=True)

    def update_fiscal_expense(self, key: str, fields: dict) -> None:
        self.expenses.update_one({"idempotency_key": key}, {"$set": fields})

    def get_fiscal_document(self, fingerprint: str):
        doc = self.documents.find_one({"fiscal_receipt.fingerprint": fingerprint})
        if doc:
            doc.pop("_id", None)
        return doc
