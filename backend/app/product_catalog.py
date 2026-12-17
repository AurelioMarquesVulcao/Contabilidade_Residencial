"""Product categories and search for the price catalog."""
import re
from processor.fiscal_receipt import plain

CATEGORY_KEYWORDS = (
    ("Hortifruti", ("tomate", "banana", "maca", "alface", "batata", "cebola", "cenoura", "laranja", "limao", "abacate", "uva", "mamao", "alho", "pimentao", "abobrinha", "brocolis")),
    ("Carnes e ovos", ("carne", "frango", "patinho", "alcatra", "bovino", "suino", "linguica", "presunto", "ovos", "ovo ", "bacon", "peixe", "file de", "tilapia")),
    ("Laticínios e frios", ("leite", "queijo", "manteiga", "margarina", "iogurte", "requeijao", "creme de leite", "mucarela", "muçarela")),
    ("Bebidas", ("agua mineral", "refrigerante", "suco", "cerveja", "vinho", "cafe", "cha ", "agua de coco")),
    ("Mercearia", ("arroz", "feijao", "farinha", "azeite", "oleo", "palmito", "leite coco", "leite de coco", "acucar", "sal ", "macarrao", "molho", "biscoito", "fuba", "aveia", "tempero", "chocolate", "pao")),
    ("Limpeza", ("detergente", "sabao", "desinfetante", "limpador", "agua sanitaria", "amaciante", "esponja", "sacola", "saco lixo")),
    ("Higiene pessoal", ("shampoo", "condicionador", "sabonete", "creme dental", "papel higienico", "desodorante", "absorvente")),
)


def normalized(value):
    return re.sub(r"\s+", " ", plain(str(value or ""))).strip()


def classify_product(name):
    value = normalized(name)
    if "leite coco" in value or "leite de coco" in value:
        return "Mercearia"
    for category, keywords in CATEGORY_KEYWORDS:
        if any(keyword in value for keyword in keywords):
            return category
    return "Outros"


def search_catalog(groups, query="", category="", offset=0, limit=30):
    groups = list(groups)
    categories = sorted({g["category"] for g in groups}, key=normalized)
    terms = normalized(query).split()
    selected_category = normalized(category)
    matches = []
    for group in groups:
        if selected_category and normalized(group["category"]) != selected_category:
            continue
        haystack = normalized(" ".join(str(group.get(k) or "") for k in ("name", "code", "category")))
        if all(term in haystack for term in terms):
            matches.append(group)
    matches.sort(key=lambda g: (normalized(g["name"]), normalized(g.get("code")), g["id"]))
    return {"items": matches[offset:offset + limit], "total": len(matches), "categories": categories,
            "offset": offset, "limit": limit, "has_more": offset + limit < len(matches)}
