from datetime import datetime, timezone
from fastapi.testclient import TestClient
from app.main import create_app


class RecordsFake:
    def __init__(self):
        self.expenses = [
            {"_id": "e1", "idempotency_key": "k1", "merchant": "Mercado", "amount": "50.00", "currency": "BRL", "purchase_date": "2026-12-03", "created_at": datetime(2026, 12, 3, tzinfo=timezone.utc), "source_text": "secret"},
            {"_id": "e2", "idempotency_key": "k2", "merchant": "Farmácia", "amount": "20.00", "currency": "BRL", "purchase_date": "2026-12-01", "created_at": datetime(2026, 12, 1, tzinfo=timezone.utc)},
        ]
        self.docs = {"k1": {"idempotency_key": "k1", "document_type": "receipt", "status": "processed", "warnings": [], "upload_id": "up1", "source_text": "hidden"}}
        self.payments = {"k1": [{"method": "pix", "amount": "50.00", "raw_label": "PIX 50,00", "document_idempotency_key": "k1"}], "k2": []}

    def list_expenses(self, limit, offset=0):
        return self.expenses[offset:offset + limit]

    def get_related(self, keys):
        return ({k: self.docs[k] for k in keys if k in self.docs}, {k: self.payments.get(k, []) for k in keys})

    def list_month_expenses(self, start, end):
        return [e for e in self.expenses if start <= e["purchase_date"] < end]


def client():
    upload_fake = type("UploadFake", (), {"create": lambda self, value: None})()
    processing_fake = type("ProcessingFake", (), {"get_upload": lambda *args: None, "get_document": lambda *args: None, "save_document": lambda *args: None, "save_expense": lambda *args: None, "save_payment": lambda *args: None})()
    return TestClient(create_app(repository=upload_fake, processing_repository=processing_fake, records_repository=RecordsFake()))


def test_expenses_api_is_read_only_shaped_and_limits_results():
    response = client().get("/api/expenses?limit=1")
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["id"] == "e1" and item["payments"] == [{"method": "pix", "amount": "50.00", "raw_label": "PIX 50,00"}]
    assert item["reconciliation"] == {"payments_total": 50.0, "matches": True}
    assert "source_text" not in response.text and "ObjectId" not in response.text


def test_insights_only_aggregates_expenses_and_reports_payment_reconciliation():
    body = client().get("/api/insights?month=2026-12").json()
    assert body == {"currency": "BRL", "month": "2026-12", "total": 70.0, "count": 2, "average": 35.0,
                    "by_merchant": [{"merchant": "Farmácia", "total": 20.0, "count": 1}, {"merchant": "Mercado", "total": 50.0, "count": 1}],
                    "reconciliation": {"matched": 1, "unmatched": 0, "unknown": 1}}


def test_insights_rejects_invalid_month():
    assert client().get("/api/insights?month=2026-13").status_code == 422
