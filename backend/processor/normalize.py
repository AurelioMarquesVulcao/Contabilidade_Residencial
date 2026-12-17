"""Deterministic heuristics for Brazilian receipts and fiscal documents."""

import hashlib
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Optional

from .models import PaymentCandidate, ReceiptCandidate

_MONEY = re.compile(r"(?:R\$\s*)?(-?\d{1,3}(?:\.\d{3})*,\d{2}|-?\d+,\d{2})")
_DATE = re.compile(r"\b(\d{2})[/.](\d{2})[/.](\d{4}|\d{2})\b")


def _plain(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))


def _amount(raw: str) -> Decimal:
    value = raw.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
    try:
        return Decimal(value).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"invalid Brazilian currency value: {raw}")


def _line_amount(line: str) -> Optional[Decimal]:
    matches = list(_MONEY.finditer(line))
    return _amount(matches[-1].group(1)) if matches else None


def _payment_method(line: str) -> Optional[str]:
    normalized = _plain(line)
    # Specific labels first, so credit/debit don't collapse to generic card.
    if "pix" in normalized:
        return "pix"
    if "vale" in normalized or "voucher" in normalized:
        return "vale"
    if "dinheiro" in normalized or "especie" in normalized:
        return "dinheiro"
    if "credito" in normalized:
        return "cartao_credito"
    if "debito" in normalized:
        return "cartao_debito"
    if "cartao" in normalized or "card" in normalized:
        return "cartao"
    return None


def normalize_receipt(text: str) -> ReceiptCandidate:
    """Turn OCR text into a single purchase plus zero or more linked payments.

    This function never emits payment methods as expenses. Ambiguous/missing totals
    are left unset and surfaced in warnings rather than guessed from arbitrary lines.
    """
    if not isinstance(text, str):
        raise TypeError("text must be str")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    normalized_text = _plain("\n".join(lines))

    invoice_markers = ("danfe", "nota fiscal", "nfc-e", "nf-e", "chave de acesso", "sat nfc")
    statement_markers = (
        "fatura", "extrato", "historico de transacoes", "historico de compras",
        "lancamentos da fatura", "atividade",
    )
    is_statement = any(marker in normalized_text for marker in statement_markers)
    document_type = (
        "extrato" if is_statement else
        "nota_fiscal" if any(marker in normalized_text for marker in invoice_markers) else
        "comprovante"
    )

    total_candidates: list[tuple[int, Decimal]] = []
    gross_candidates: list[Decimal] = []
    discount_candidates: list[Decimal] = []
    payment_candidates: list[PaymentCandidate] = []
    for index, line in enumerate(lines):
        plain_line = _plain(line)
        amount = _line_amount(line)
        if amount is not None and any(marker in plain_line for marker in ("subtotal", "total bruto", "valor bruto")):
            gross_candidates.append(amount)
        if amount is not None and "desconto" in plain_line:
            discount_candidates.append(abs(amount))
        if any(marker in plain_line for marker in ("total", "valor a pagar")) and amount is not None:
            # Ignore subtotal/discount/previous-total lines where a final amount follows.
            if not any(marker in plain_line for marker in ("subtotal", "desconto", "total de itens")):
                total_candidates.append((index, amount))
        method = _payment_method(line)
        if method:
            # OCRs commonly place the method and its paid amount on the same row.
            payment_candidates.append(PaymentCandidate(method=method, amount=amount, raw_label=line))

    purchase_amount = total_candidates[-1][1] if total_candidates else None
    warnings: list[str] = []
    if is_statement:
        # Statement totals summarize several transactions; never turn them into a new expense.
        purchase_amount = None
        warnings.append("extrato_aguardando_vinculacao")
    if purchase_amount is None:
        if not is_statement:
            warnings.append("total_da_compra_nao_identificado")

    gross_amount = gross_candidates[-1] if gross_candidates else None
    discount_amount = discount_candidates[-1] if discount_candidates else None
    discount_validation = None
    if gross_amount is not None and discount_amount is not None and purchase_amount is not None:
        discount_validation = gross_amount - discount_amount == purchase_amount
        if not discount_validation:
            warnings.append("desconto_nao_confere_com_total_liquido")

    merchant = None
    skip_words = ("cnpj", "cpf", "nota fiscal", "danfe", "nfc-e", "nf-e", "chave de acesso")
    # Prefer the seller's legal/trade name over noisy OCR fragments near the top
    # of photographed NFC-e receipts (often the first several lines are garbled).
    merchant_markers = ("supermercado", "market", "mercado", "comercio", "comercial", "restaurante", "farmacia", "drogaria", "ltda", "s/a")
    candidates = lines[:16]
    merchant = next((line for line in candidates
                     if any(marker in _plain(line) for marker in merchant_markers)
                     and not any(word in _plain(line) for word in skip_words)
                     and not _DATE.search(line) and not _MONEY.search(line)), None)
    for line in candidates if merchant is None else []:
        plain_line = _plain(line)
        if len(line) >= 2 and not any(word in plain_line for word in skip_words) and not _DATE.search(line) and not _MONEY.search(line):
            merchant = line
            break

    date = None
    for line in lines:
        found = _DATE.search(line)
        if found:
            day, month, year = found.groups()
            date = f"{'20' + year if len(year) == 2 else year}-{month}-{day}"
            break

    invoice_number = None
    for line in lines:
        match = re.search(r"(?:numero|n[úu]mero|n[ºo.]?)\s*[:#-]?\s*(\d{3,})", line, re.IGNORECASE)
        if match:
            invoice_number = match.group(1)
            break

    # Stable dedupe token based on normalized document text, not payment rows.
    dedupe_material = re.sub(r"\s+", " ", normalized_text).strip()
    idempotency_key = hashlib.sha256(dedupe_material.encode("utf-8")).hexdigest()
    return ReceiptCandidate(
        document_type=document_type,
        merchant=merchant,
        gross_amount=gross_amount,
        discount_amount=discount_amount,
        purchase_amount=purchase_amount,
        discount_validation=discount_validation,
        currency="BRL",
        purchase_date=date,
        invoice_number=invoice_number,
        payments=tuple(payment_candidates),
        idempotency_key=idempotency_key,
        source_text=text,
        warnings=tuple(warnings),
    )
