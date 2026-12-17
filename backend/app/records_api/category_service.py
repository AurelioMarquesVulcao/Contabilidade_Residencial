import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation


CATEGORY_RULES = (
    ("Transporte", ("uber", "99app", "99 pop", "99 taxi", "taxi", "posto", "combustivel", "estacionamento", "pedagio", "metro", "onibus", "bilhete unico", "shell", "ipiranga", "ale combustiveis")),
    ("Joias", ("tellerina", "vivara", "life by vivara", "joalheria", "joias")),
    ("Streaming", ("netflix", "apple", "amazon", "globoplay", "disney+", "walt disney company", "spotify", "youtube premium", "hbo max", "max com", "paramount+", "deezer", "crunchyroll", "prime video", "amazon prime video")),
    ("Vestuário e acessórios", ("aviator", "adidas", "cia maritima", "lacoste", "riachuelo", "the north face", "track field", "loungerie", "hope - franquia", "farm ")),
    ("Beleza e cuidados pessoais", ("3f barbers", "barbearia", "sephora", "zaete cosmetica", "cabeleireiro", "salao de beleza")),
    ("Mercado", ("atlas de iguacu", "supermarket", "supermercado", "supermercados", "mercado", "hortifruti", "mercearia", "atacadao", "assai")),
    ("Alimentação", ("ifood", "99food", "buddha", "azanas", "restaurante", "rest", "padaria", "lanchonete", "cafeteria", "cafe ", "pizzaria", "hamburguer", "delivery", "food", "bistro", "sorveteria")),
    ("Saúde e farmácia", ("farmalife", "farmacia", "drog ", "drogaria", "drogasil", "drogasmil", "clinic", "hospital", "laboratorio", "odonto")),
    ("Pets", ("american pet", "pet shop", "petshop", "racoes", "veterin", "cobasi", "petz")),
    ("Casa e contas", ("energia", "luz", "agua", "gas", "internet", "telefon", "condominio", "aluguel", "saneamento")),
    ("Compras e serviços", ("amazon", "mercado livre", "shopee", "magalu", "lojas", "servicos", "assinatura")),
)


def _plain(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value.lower())
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


def classify_merchant(merchant: str | None) -> str:
    normalized = re.sub(r"\s+", " ", _plain(merchant or ""))
    for category, keywords in CATEGORY_RULES:
        if any(keyword in normalized for keyword in keywords):
            return category
    return "Outros"


def _amount(value) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        return Decimal(0)


def _number(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


class CategoryService:
    def __init__(self, repository):
        self.repository = repository

    def summarize(self, month: str) -> dict:
        year, month_number = map(int, month.split("-"))
        start = date(year, month_number, 1).isoformat()
        end = date(year + (month_number == 12), 1 if month_number == 12 else month_number + 1, 1).isoformat()
        rows = self.repository.list_month_expenses(start, end)
        groups: dict[str, dict] = {}
        total = Decimal(0)
        currency = rows[0].get("currency") if rows else "BRL"
        for row in rows:
            merchant = row.get("merchant") or "Compra sem identificação"
            amount = _amount(row.get("amount"))
            total += amount
            category = row.get("category") or classify_merchant(merchant)
            group = groups.setdefault(category, {"total": Decimal(0), "count": 0, "merchants": {}, "transactions": []})
            group["total"] += amount
            group["count"] += 1
            group["transactions"].append({"merchant": merchant, "amount": _number(amount), "purchase_date": row.get("purchase_date")})
            merchant_group = group["merchants"].setdefault(merchant, {"total": Decimal(0), "count": 0})
            merchant_group["total"] += amount
            merchant_group["count"] += 1
        categories = []
        for name, group in groups.items():
            categories.append({
                "category": name,
                "total": _number(group["total"]),
                "count": group["count"],
                "share": round(float(group["total"] / total * 100), 1) if total else 0,
                "merchants": [
                    {"merchant": merchant, "total": _number(values["total"]), "count": values["count"]}
                    for merchant, values in sorted(group["merchants"].items(), key=lambda item: item[1]["total"], reverse=True)
                ],
                "transactions": group["transactions"],
            })
        categories.sort(key=lambda item: item["total"], reverse=True)
        return {"currency": currency, "month": month, "total": _number(total), "count": len(rows), "categories": categories}
