from typing import Any


class MongoRecordsRepository:
    """Read-only adapter over processed records collections."""

    def __init__(self, documents: Any, expenses: Any, payments: Any) -> None:
        self.documents, self.expenses, self.payments = documents, expenses, payments

    def list_expenses(self, limit: int, offset: int = 0) -> list[dict]:
        rows = list(self.expenses.find({}).sort("created_at", -1).skip(offset).limit(limit))
        return rows

    def get_related(self, keys: list[str]) -> tuple[dict[str, dict], dict[str, list[dict]]]:
        if not keys:
            return {}, {}
        expense_rows = list(self.expenses.find(
            {"idempotency_key": {"$in": keys}},
            {"idempotency_key": 1, "document_idempotency_key": 1},
        ))
        document_keys = [row.get("document_idempotency_key") for row in expense_rows if row.get("document_idempotency_key")]
        docs = list(self.documents.find({"idempotency_key": {"$in": list(set(keys + document_keys))}}))
        payments = list(self.payments.find({"document_idempotency_key": {"$in": keys}}))
        documents = {doc.get("idempotency_key"): doc for doc in docs}
        docs_by_key = {doc.get("idempotency_key"): doc for doc in docs}
        for row in expense_rows:
            related = docs_by_key.get(row.get("document_idempotency_key"))
            if related:
                documents[row.get("idempotency_key")] = related
        grouped: dict[str, list[dict]] = {key: [] for key in keys}
        for payment in payments:
            grouped.setdefault(payment.get("document_idempotency_key"), []).append(payment)
        return documents, grouped

    def list_month_expenses(self, start, end) -> list[dict]:
        return list(self.expenses.find({"purchase_date": {"$gte": start, "$lt": end}}).sort("purchase_date", -1))
