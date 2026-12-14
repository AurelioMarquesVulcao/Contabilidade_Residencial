from typing import Any


class MongoRecordsRepository:
    """Read-only adapter over processed records collections."""

    def __init__(self, documents: Any, expenses: Any, payments: Any) -> None:
        self.documents, self.expenses, self.payments = documents, expenses, payments

    def list_expenses(self, limit: int) -> list[dict]:
        rows = list(self.expenses.find({}).sort("created_at", -1).limit(limit))
        return rows

    def get_related(self, keys: list[str]) -> tuple[dict[str, dict], dict[str, list[dict]]]:
        if not keys:
            return {}, {}
        docs = list(self.documents.find({"idempotency_key": {"$in": keys}}))
        payments = list(self.payments.find({"document_idempotency_key": {"$in": keys}}))
        documents = {doc.get("idempotency_key"): doc for doc in docs}
        grouped: dict[str, list[dict]] = {key: [] for key in keys}
        for payment in payments:
            grouped.setdefault(payment.get("document_idempotency_key"), []).append(payment)
        return documents, grouped

    def list_month_expenses(self, start, end) -> list[dict]:
        return list(self.expenses.find({"purchase_date": {"$gte": start, "$lt": end}}).sort("purchase_date", -1))
