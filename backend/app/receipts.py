"""Fiscal receipt review, price history and household inventory."""
import hashlib
import re
from datetime import date as Date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from processor.fiscal_receipt import plain
from .product_catalog import classify_product, search_catalog

router = APIRouter(prefix="/api", tags=["receipts"])
Positive = Annotated[Decimal, Field(gt=0, le=Decimal("1000000"), max_digits=12, decimal_places=3)]
Money = Annotated[Decimal, Field(ge=0, le=Decimal("10000000"), max_digits=12, decimal_places=2)]


class ProductEdit(BaseModel):
    code: str = Field(default="", max_length=32)
    name: str = Field(min_length=1, max_length=200)
    quantity: Positive
    unit: str = Field(pattern=r"^(UN|KG|L|LT|PC|CX)$")
    unit_price: Money
    discount: Money = Decimal(0)
    track: bool = True
    category: str = Field(default="", max_length=80)


class ReceiptEdit(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    cnpj: str = Field(default="", max_length=20)
    address: str = Field(default="", max_length=300)
    number: str = Field(default="", max_length=30)
    series: str = Field(default="", max_length=20)
    date: Date
    time: str = Field(default="", pattern=r"^(|(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?)$")
    total: Money
    adjustment: Decimal = Field(default=Decimal(0), ge=-10000000, le=10000000, decimal_places=2)
    products: list[ProductEdit] = Field(min_length=1, max_length=500)


class Withdrawal(BaseModel):
    product_id: str = Field(min_length=1, max_length=150)
    quantity: Positive
    date: Date
    reason: str = Field(default="Consumo", max_length=100)
    request_id: str = Field(min_length=8, max_length=100)


def milli(value):
    return int((Decimal(str(value)) * 1000).to_integral_value(rounding=ROUND_HALF_UP))


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def valid_gtin(code):
    if not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(x) for x in code]
    check = (10 - sum(n * (3 if i % 2 == 0 else 1) for i, n in enumerate(reversed(digits[:-1]))) % 10) % 10
    return check == digits[-1]


def product_key(product, receipt):
    code = str(product.get("code") or "").strip()
    unit = product.get("unit", "UN")
    if valid_gtin(code):
        identity = "gtin:" + code
    elif code:
        identity = "local:" + str(receipt.get("cnpj") or receipt.get("company") or "") + ":" + code
    else:
        identity = "name:" + plain(product.get("name") or "").strip()
    return hashlib.sha256((identity + ":" + unit).encode()).hexdigest()


def get_document(request, key):
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise HTTPException(404, "Nota não encontrada.")
    doc = request.app.state.receipt_documents.find_one({"idempotency_key": key, "document_type": "nota_fiscal"}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Nota não encontrada.")
    return doc


def stocked_indexes(request, key):
    indexes = set()
    for row in request.app.state.inventory.find({"movements.receipt_key": key}, {"movements": 1}):
        indexes.update(m["item_index"] for m in row.get("movements", []) if m.get("receipt_key") == key)
    return sorted(indexes)


@router.get("/receipts")
def list_receipts(request: Request, offset: int = 0, limit: int = 50):
    if offset < 0 or not 1 <= limit <= 100:
        raise HTTPException(422, "Paginação inválida.")
    rows = list(request.app.state.receipt_documents.find(
        {"document_type": "nota_fiscal"}, {"_id": 0, "source_text": 0}
    ).sort("created_at", -1).skip(offset).limit(limit + 1))
    return {"items": [{"key": d["idempotency_key"], "upload_id": d.get("upload_id"),
        "company": (d.get("fiscal_receipt") or {}).get("company") or d.get("merchant"),
        "date": d.get("purchase_date"), "total": d.get("purchase_amount"),
        "has_items": bool((d.get("fiscal_receipt") or {}).get("products"))}
        for d in rows[:limit]], "has_more": len(rows) > limit}


@router.get("/receipts/{key}")
def receipt_detail(key: str, request: Request):
    doc = get_document(request, key)
    return {"key": key, "upload_id": doc.get("upload_id"), "receipt": doc.get("fiscal_receipt"),
            "stocked_indexes": stocked_indexes(request, key), "total": doc.get("purchase_amount")}


@router.put("/receipts/{key}")
def review_receipt(key: str, body: ReceiptEdit, request: Request):
    doc = get_document(request, key)
    if stocked_indexes(request, key):
        raise HTTPException(409, "A nota já tem entradas no estoque. Revise antes de dar entrada.")
    if not body.company.strip() or any(not p.name.strip() for p in body.products):
        raise HTTPException(422, "Informe a empresa e o nome de cada produto.")
    products = []
    subtotal = Decimal(0)
    for p in body.products:
        gross = money(p.quantity * p.unit_price)
        net = gross - p.discount
        if net < 0:
            raise HTTPException(422, "Desconto maior que o valor do item.")
        subtotal += net
        products.append({"code": p.code.strip(), "name": p.name.strip(), "quantity": str(p.quantity),
            "unit": p.unit, "unit_price": str(p.unit_price), "gross": str(gross),
            "discount": str(p.discount), "net": str(net), "track": p.track,
            "category": p.category.strip() or classify_product(p.name)})
    if subtotal + body.adjustment != body.total:
        raise HTTPException(422, "A soma dos itens e do ajuste deve corresponder ao total.")
    from .records_api.category_service import classify_merchant
    fiscal = {**(doc.get("fiscal_receipt") or {}), "company": body.company.strip(),
        "cnpj": body.cnpj.strip(), "address": body.address.strip(), "date": body.date.isoformat(),
        "number": body.number.strip(), "series": body.series.strip(),
        "time": body.time, "total": str(body.total), "adjustment": str(body.adjustment),
        "products": products, "items_validated": True, "reviewed": True}
    request.app.state.receipt_documents.update_one({"idempotency_key": key}, {"$set": {
        "fiscal_receipt": fiscal, "merchant": fiscal["company"], "purchase_date": fiscal["date"],
        "purchase_amount": fiscal["total"]}})
    request.app.state.receipt_expenses.update_one({"idempotency_key": key}, {"$set": {
        "merchant": fiscal["company"], "purchase_date": fiscal["date"], "purchase_time": fiscal["time"],
        "address": fiscal["address"], "cnpj": fiscal["cnpj"], "amount": fiscal["total"],
        "category": classify_merchant(fiscal["company"])}, "$setOnInsert": {
        "idempotency_key": key, "document_idempotency_key": key, "upload_id": doc.get("upload_id"),
        "currency": "BRL", "created_at": datetime.now(timezone.utc)}}, upsert=True)
    return {"ok": True}


@router.post("/receipts/{key}/stock")
def add_stock(key: str, request: Request):
    doc = get_document(request, key)
    fiscal = doc.get("fiscal_receipt") or {}
    if not fiscal.get("items_validated") or not fiscal.get("reviewed"):
        raise HTTPException(409, "Confira e salve os itens antes de dar entrada.")
    inventory = request.app.state.inventory
    added = 0
    for index, product in enumerate(fiscal.get("products", [])):
        if not product.get("track", True):
            continue
        qty = milli(product["quantity"])
        if qty <= 0:
            continue
        pid = product_key(product, fiscal)
        movement_id = f"receipt:{key}:{index}"
        movement = {"id": movement_id, "type": "entrada", "quantity_milli": qty,
            "date": fiscal.get("date"), "reason": "Nota fiscal", "receipt_key": key, "item_index": index}
        try:
            inventory.update_one({"_id": pid}, {"$setOnInsert": {"name": product["name"],
                "unit": product["unit"], "code": product.get("code", ""), "quantity_milli": 0, "movements": []}}, upsert=True)
        except DuplicateKeyError:
            pass
        result = inventory.update_one({"_id": pid, "movements.id": {"$ne": movement_id}},
            {"$inc": {"quantity_milli": qty}, "$push": {"movements": movement}})
        added += result.modified_count
    return {"added": added, "stocked_indexes": stocked_indexes(request, key)}


@router.get("/inventory")
def inventory_list(request: Request):
    rows = []
    for item in request.app.state.inventory.find({}).sort("name", 1):
        rows.append({"id": item["_id"], "name": item.get("name"), "code": item.get("code"),
            "unit": item.get("unit"), "quantity": item.get("quantity_milli", 0) / 1000,
            "movements": item.get("movements", [])[-50:]})
    return {"items": rows}


@router.post("/inventory/withdrawals")
def withdraw(body: Withdrawal, request: Request):
    qty = milli(body.quantity)
    movement_id = "withdrawal:" + body.request_id
    collection = request.app.state.inventory
    movement = {"id": movement_id, "type": "baixa", "quantity_milli": qty,
                "date": body.date.isoformat(), "reason": body.reason}
    result = collection.find_one_and_update({"_id": body.product_id, "quantity_milli": {"$gte": qty},
        "movements.id": {"$ne": movement_id}}, {"$inc": {"quantity_milli": -qty}, "$push": {"movements": movement}},
        return_document=ReturnDocument.AFTER)
    if not result:
        prior = collection.find_one({"_id": body.product_id, "movements.id": movement_id})
        if prior:
            return {"quantity": prior["quantity_milli"] / 1000}
        raise HTTPException(409, "Produto inexistente ou saldo insuficiente.")
    return {"quantity": result["quantity_milli"] / 1000}


@router.get("/product-prices")
def product_prices(request: Request, q: str = Query("", max_length=100),
                   category: str = Query("", max_length=80),
                   offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100)):
    groups = {}
    for doc in request.app.state.receipt_documents.find(
        {"document_type": "nota_fiscal", "fiscal_receipt.reviewed": True},
        {"_id": 0, "idempotency_key": 1, "fiscal_receipt": 1}):
        fiscal = doc.get("fiscal_receipt") or {}
        for product in fiscal.get("products", []):
            try:
                qty = Decimal(str(product["quantity"]))
                net = Decimal(str(product["net"]))
                if qty <= 0:
                    continue
                pid = product_key(product, fiscal)
                group = groups.setdefault(pid, {"id": pid, "name": product["name"], "unit": product["unit"],
                    "code": product.get("code"), "category": product.get("category") or classify_product(product["name"]), "offers": []})
                group["offers"].append({"company": fiscal.get("company"), "date": fiscal.get("date"),
                    "quantity": str(qty), "unit_price": str(money(net / qty)), "receipt_key": doc["idempotency_key"]})
            except (KeyError, InvalidOperation, ZeroDivisionError):
                continue
    return search_catalog(groups.values(), q, category, offset, limit)
