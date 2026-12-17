"""Local text extraction and parsing for Brazilian bank statement PDFs."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .bank_activity import ActivityTransaction, _merchant, _plain

_DATE_TIME = re.compile(r"(?P<date>\d{2}/\d{2}/\d{4})\s+(?P<hour>\d{2})[\s:.-]+(?P<minute>\d{2})")
_MONEY = re.compile(r"R\$\s*([+-]?\s*\d{1,3}(?:\.\d{3})*,\d{2}|[+-]?\s*\d+,\d{2})", re.I)


class PDFTextExtractionError(RuntimeError):
    pass


def extract_pdf_text(path: Path, *, timeout_seconds: int = 90) -> str:
    """Extract embedded PDF text locally with Poppler; never uses a remote service."""
    executable = shutil.which("pdftotext")
    if not executable:
        raise PDFTextExtractionError("pdftotext (Poppler) não está instalado")
    try:
        result = subprocess.run(
            [executable, "-layout", str(path), "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise PDFTextExtractionError("Tempo limite na extração do PDF") from exc
    if result.returncode:
        raise PDFTextExtractionError("Não foi possível extrair texto do PDF")
    return result.stdout.decode("utf-8", errors="replace")


def is_bank_statement_pdf(text: str) -> bool:
    plain = _plain(text)
    return "extrato por periodo" in plain and bool(re.search(r"periodo de\s+\d{2}/\d{2}/\d{4}", plain))


def _money_value(raw: str) -> Decimal | None:
    raw = re.sub(r"\s+", "", raw).replace(".", "").replace(",", ".")
    try:
        return abs(Decimal(raw)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _amount_and_balance_after_timestamp(line: str, start: int) -> tuple[Decimal, Decimal | None] | None:
    matches = list(_MONEY.finditer(line, start))
    if not matches:
        return None
    amount = _money_value(matches[0].group(1))
    balance = _money_value(matches[1].group(1)) if len(matches) > 1 else None
    return (amount, balance) if amount is not None else None


def _classify(description: str) -> tuple[str, str | None]:
    plain = _plain(description)
    if "pagamento fatura" in plain or "pagamento de fatura" in plain:
        return "card_bill", None
    if plain.startswith("estorno"):
        vendor = re.sub(r"^estorno\s+(?:de\s+)?", "", description, flags=re.I).strip()
        return "refund", _merchant(vendor, vendor)
    if plain.startswith("pix recebido") or plain.startswith("resgate de cashback"):
        return "income", None
    if plain.startswith(("resgate em cofrinho", "aplicacao em cofrinho", "aplicacao em poupa fatura", "resgate em poupa fatura", "aplicacao em viracredito", "resgate em viracredito")):
        return "transfer", None
    if plain.startswith("pix enviado"):
        vendor = re.sub(r"^pix enviado para\s+", "", description, flags=re.I).strip()
        merchant = _merchant(vendor, vendor)
        known_purchase = any(token in _plain(vendor) for token in (
            "99 food", "99food", "ifood", "uber", "marketplace", "aguas do rio",
            "mais mobi", "conselho regional", "claro", "vivo", "light servicos",
        ))
        return ("expense", merchant or vendor[:100]) if known_purchase else ("transfer", None)
    if plain.startswith("transferencia"):
        return "transfer", None
    return "expense", _merchant(description, description) or description[:100]


def parse_bank_statement_pdf(text: str) -> list[ActivityTransaction]:
    """Parse dated transaction rows; exclude balance columns and non-purchase flows."""
    transactions: list[ActivityTransaction] = []
    occurrences: dict[str, int] = {}
    previous_balance: Decimal | None = None
    for line in text.splitlines():
        match = _DATE_TIME.search(line)
        if not match:
            continue
        values = _amount_and_balance_after_timestamp(line, match.end())
        if values is None:
            continue
        amount, balance = values
        description = line[:match.start()].strip(" \t|-")
        if not description:
            continue
        day, month, year = match.group("date").split("/")
        transaction_date = f"{year}-{month}-{day}"
        transaction_time = f"{match.group('hour')}:{match.group('minute')}"
        classification, merchant = _classify(description)
        if previous_balance is not None and balance is not None:
            balance_delta = balance - previous_balance
            if abs(abs(balance_delta) - amount) <= Decimal("0.02") and balance_delta > 0 and classification == "expense":
                # Poppler may omit the debit-sign glyph. The running balance
                # establishes that this merchant row is a credit/refund.
                classification = "refund"
        if classification == "refund":
            amount = -amount
        if balance is not None:
            previous_balance = balance
        fingerprint = "|".join((transaction_date, transaction_time, _plain(merchant or description), str(amount), classification))
        occurrences[fingerprint] = occurrences.get(fingerprint, 0) + 1
        occurrence = occurrences[fingerprint]
        key_material = fingerprint if occurrence == 1 else f"{fingerprint}|repeat:{occurrence}"
        key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
        transactions.append(ActivityTransaction(
            date=transaction_date,
            time=transaction_time,
            merchant=merchant,
            amount=str(amount),
            classification=classification,
            payment_method="debito" if classification == "expense" else None,
            idempotency_key=key,
            description=description[:160],
        ))
    return transactions


def statement_fingerprint(text: str) -> str:
    normalized = " ".join(unicodedata.normalize("NFKC", text).split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
