from datetime import date
from decimal import Decimal, InvalidOperation


def _id(value):
    return str(value) if value is not None else None


def _amount(value):
    try:
        return Decimal(str(value)) if value is not None else Decimal(0)
    except (InvalidOperation, ValueError):
        return Decimal(0)


def _number(value):
    return float(value)


class RecordsService:
    def __init__(self, repository):
        self.repository = repository

    def expenses(self, limit: int, offset: int = 0):
        rows = self.repository.list_expenses(limit + 1, offset)
        has_more = len(rows) > limit
        rows = rows[:limit]
        keys = [row.get("idempotency_key") for row in rows if row.get("idempotency_key")]
        docs, payments_by_key = self.repository.get_related(keys)
        items = []
        for row in rows:
            key = row.get("idempotency_key")
            doc = docs.get(key)
            payments = payments_by_key.get(key, [])
            payment_total = sum((_amount(p.get("amount")) for p in payments), Decimal(0))
            expense_amount = _amount(row.get("amount"))
            items.append({
                "id": _id(row.get("_id", key)), "merchant": row.get("merchant"),
                "amount": row.get("amount"), "currency": row.get("currency"),
                "purchase_date": row.get("purchase_date"), "created_at": row.get("created_at"),
                "purchase_time": row.get("purchase_time"), "address": row.get("address"),
                "cnpj": row.get("cnpj"), "category": row.get("category"),
                "receipt_key": key if doc and doc.get("document_type") == "nota_fiscal" else None,
                "document": None if doc is None else {
                    "document_type": doc.get("document_type"), "status": doc.get("status"),
                    "warnings": doc.get("warnings", []), "upload_id": _id(doc.get("upload_id")),
                    "gross_amount": doc.get("gross_amount"), "discount_amount": doc.get("discount_amount"),
                    "discount_validation": doc.get("discount_validation"),
                },
                "payments": [{"method": p.get("method"), "amount": p.get("amount"), "raw_label": p.get("raw_label")} for p in payments],
                "reconciliation": {"payments_total": _number(payment_total), "matches": payment_total == expense_amount if payments else None},
            })
        next_offset = offset + len(items)
        return {"items": items, "has_more": has_more, "next_offset": next_offset}

    def insights(self, month: str):
        year, month_num = map(int, month.split("-"))
        start = date(year, month_num, 1).isoformat()
        end = date(year + (month_num == 12), 1 if month_num == 12 else month_num + 1, 1).isoformat()
        rows = self.repository.list_month_expenses(start, end)
        keys = [row.get("idempotency_key") for row in rows if row.get("idempotency_key")]
        _, payments_by_key = self.repository.get_related(keys)
        totals = {}
        total = Decimal(0)
        currency = rows[0].get("currency") if rows else None
        matched = unmatched = unknown = 0
        for row in rows:
            amount = _amount(row.get("amount"))
            total += amount
            merchant = row.get("merchant") or "Desconhecido"
            slot = totals.setdefault(merchant, [Decimal(0), 0])
            slot[0] += amount
            slot[1] += 1
            payments = payments_by_key.get(row.get("idempotency_key"), [])
            if not payments:
                unknown += 1
            elif sum((_amount(p.get("amount")) for p in payments), Decimal(0)) == amount:
                matched += 1
            else:
                unmatched += 1
        count = len(rows)
        return {"currency": currency, "month": month, "total": _number(total), "count": count,
                "average": _number(total / count) if count else 0,
                "by_merchant": [{"merchant": name, "total": _number(data[0]), "count": data[1]} for name, data in sorted(totals.items())],
                "reconciliation": {"matched": matched, "unmatched": unmatched, "unknown": unknown}}
