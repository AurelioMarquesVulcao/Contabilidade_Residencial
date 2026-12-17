"""Row-level classification for bank and rideshare activity screenshots."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from .models import OCRLayout, OCRWord

_MONTHS = {
    "jan": 1, "janeiro": 1, "fev": 2, "fevereiro": 2, "mar": 3, "marco": 3,
    "abr": 4, "abril": 4, "mai": 5, "maio": 5, "jun": 6, "junho": 6,
    "jul": 7, "julho": 7, "ago": 8, "agosto": 8, "set": 9, "setembro": 9,
    "out": 10, "outubro": 10, "nov": 11, "novembro": 11, "dez": 12, "dezembro": 12,
}
_AMOUNT = re.compile(r"(?:R\$\s*)?([+-]?\d{1,3}(?:\.\d{3})*,\d{2}|[+-]?\d+,\d{2})", re.I)
_TIME = re.compile(r"\b(\d{1,2})\s*[:h]\s*(\d{2})\b", re.I)
_DATE = re.compile(r"\b(\d{1,2})\s*(?:de\s+)?([a-z]{3,9})\.?\s*(20\d{2})?\b", re.I)


def _plain(value: str) -> str:
    value = "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", value).strip()


@dataclass(frozen=True)
class ActivityTransaction:
    date: str | None
    time: str | None
    merchant: str | None
    amount: str
    classification: str
    payment_method: str | None
    idempotency_key: str
    description: str

    def to_document(self) -> dict:
        return asdict(self)


def detect_activity_type(text: str) -> str | None:
    """Identify transaction-list screenshots without treating their balance as a purchase."""
    plain = _plain(text)
    if "atividade" in plain and ("uberx" in plain or "uber" in plain):
        return "uber_activity"
    # Cropped banking screenshots may omit the title. A cluster of timestamps,
    # amounts, and banking labels is stronger evidence of a transaction list than
    # of a single receipt (and avoids treating the whole screen as one purchase).
    amount_count = len(_AMOUNT.findall(plain))
    time_count = len(_TIME.findall(plain))
    if amount_count >= 3 and time_count >= 3 and any(
        label in plain for label in ("pix", "enviados", "recebidos", "transporte")
    ):
        return "bank_activity"
    if "virtual no credito" in plain or (
        "cartao" in plain and any(label in plain for label in ("fatura", "historico de compras", "lancamentos da fatura", "limite disponivel"))
    ):
        return "card_activity"
    if "historico" in plain and ("saldo em conta" in plain or "transacao" in plain):
        return "bank_activity"
    if "extrato" in plain and ("pix" in plain or "uber" in plain or "cartao" in plain):
        return "bank_activity"
    return None


def _line_groups(words: tuple[OCRWord, ...], tolerance: float = 18.0) -> list[tuple[float, list[OCRWord]]]:
    groups: list[tuple[float, list[OCRWord]]] = []
    for word in sorted(words, key=lambda item: (item.center_y, item.left)):
        if groups and abs(word.center_y - groups[-1][0]) <= tolerance:
            old_y, members = groups[-1]
            members.append(word)
            groups[-1] = ((old_y * (len(members) - 1) + word.center_y) / len(members), members)
        else:
            groups.append((word.center_y, [word]))
    return groups


def _parse_dates(groups: list[tuple[float, list[OCRWord]]], default_year: int) -> list[tuple[float, str]]:
    dates = []
    for y, words in groups:
        text = _plain(" ".join(word.text for word in sorted(words, key=lambda item: item.left)))
        # Also recognize compact Uber labels such as "dez. 11".
        match = _DATE.search(text)
        if not match:
            month_first = re.search(r"\b([a-z]{3,9})\.?\s+(\d{1,2})(?:\s+(20\d{2}))?\b", text)
            if month_first:
                month_name, day, year = month_first.groups()
            else:
                continue
        else:
            day, month_name, year = match.groups()
        month = _MONTHS.get(month_name[:3]) or _MONTHS.get(month_name)
        if not month:
            continue
        try:
            dates.append((y, date(int(year or default_year), month, int(day)).isoformat()))
        except ValueError:
            continue
    return dates


def _parse_left_date_badges(words: tuple[OCRWord, ...], width: int, default_year: int) -> list[tuple[float, str]]:
    """Read Uber's narrow date badges, where month and day are separate OCR lines."""
    badges = []
    left_column = [word for word in words if word.left < width * 0.15]
    for month_word in left_column:
        month_name = _plain(month_word.text).rstrip(".")
        month = _MONTHS.get(month_name[:3]) or _MONTHS.get(month_name)
        if not month:
            continue
        day_words = [
            word for word in left_column
            if 0 < word.center_y - month_word.center_y <= 48
            and re.fullmatch(r"\d{1,2}", word.text)
        ]
        if not day_words:
            continue
        day_word = min(day_words, key=lambda word: word.center_y)
        try:
            badge_date = date(default_year, month, int(day_word.text)).isoformat()
        except ValueError:
            continue
        badges.append((day_word.center_y, badge_date))
    return badges


def _amount_from_line(text: str) -> Decimal | None:
    match = _AMOUNT.search(text)
    if not match:
        return None
    raw = match.group(1).replace(".", "").replace(",", ".")
    try:
        return Decimal(raw).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _is_category_only(text: str) -> bool:
    plain = _plain(text)
    categories = {
        "transporte", "mercado", "bares e restaurantes", "bares restaurantes",
        "assinaturas e servicos", "cuidados pessoais", "enviados", "recebidos",
        "cartao virtual no credito", "historico", "extrato", "atividade",
    }
    return plain in categories or bool(_TIME.fullmatch(plain))


def _merchant(description: str, context: str) -> str | None:
    combined = _plain(f"{description} {context}")
    aliases = (
        ("Uber", r"uber|uberx"),
        ("99Food", r"99\s*food"),
        ("Padaria", r"padaria|mercearia"),
        ("Supermercado", r"supermarket|supermercado|supermercados"),
        ("Mercado Livre", r"mercado\s*livre|mercadolivre"),
        ("Pet Shop", r"pet\s*shop"),
        ("Drogaria", r"drug|perfumaria"),
        ("Amazon", r"amazon"),
        ("Apple", r"apple"),
        ("Vivo", r"vivo"),
        ("Shopee", r"shopee"),
        ("Buddha", r"buddha|budda"),
        ("Chocolate", r"pedaco\s*de\s*chocolate"),
        ("99Food", r"99food"),
    )
    for label, pattern in aliases:
        if re.search(pattern, combined):
            return label
    if re.search(r"bares?\s*(?:e\s*)?restaurantes?|food", combined):
        return "Alimentação"
    if "transporte" in combined:
        return "Transporte"
    if "cuidados pessoais" in combined:
        return "Cuidados pessoais"
    if "assinaturas e servicos" in combined:
        return "Assinaturas"
    if "mercado" in combined:
        return "Mercado"
    # Transaction phrases are labels, not merchants.
    if "pix recebido" in combined:
        return None
    if "pix enviado" in combined:
        return None
    raw = re.sub(r"\b(?:r\$|br|sao paulo|rio de janeiro)\b", " ", description, flags=re.I)
    raw = _TIME.sub(" ", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" -|,:;")
    if len(re.sub(r"[^a-z]", "", _plain(raw))) < 5:
        return None
    return raw[:100] or None


def parse_activity_transactions(
    layout: OCRLayout, *, activity_type: str, default_year: int
) -> list[ActivityTransaction]:
    groups = _line_groups(layout.words)
    if not groups:
        return []
    width = layout.width or max(word.left + word.width for word in layout.words)
    height = layout.height or max(word.top + word.height for word in layout.words)
    dates = _parse_dates(groups, default_year)
    if activity_type == "uber_activity":
        dates.extend(_parse_left_date_badges(layout.words, width, default_year))
    transactions: list[ActivityTransaction] = []

    for index, (y, words) in enumerate(groups):
        line = " ".join(word.text for word in sorted(words, key=lambda item: item.left))
        amount = _amount_from_line(line)
        # The running balance/header is not a transaction. Restrict amount detection
        # to the right column and below the account/card header.
        if amount is None or y < height * 0.20 or "saldo" in _plain(line):
            continue
        line_min_x = min(word.left for word in words)
        if line_min_x < width * 0.62 and not any(word.left > width * 0.67 for word in words):
            continue

        nearby = [(near_y, near_words) for near_y, near_words in groups if abs(near_y - y) <= 120]
        context = " ".join(
            word.text for _, near_words in nearby for word in sorted(near_words, key=lambda item: item.left)
        )
        # The merchant is normally on the same baseline as the amount. If OCR splits
        # columns, use the closest left-column line, excluding category/time labels.
        same_line_left = [word for word in words if word.left < width * 0.70]
        description = " ".join(word.text for word in sorted(same_line_left, key=lambda item: item.left)).strip()
        if not description or _is_category_only(description):
            left_lines = []
            for near_y, near_words in nearby:
                left = [word for word in near_words if word.left < width * 0.70]
                candidate = " ".join(word.text for word in sorted(left, key=lambda item: item.left)).strip()
                if candidate and not _is_category_only(candidate) and re.search(r"[A-Za-zÀ-ÿ]", candidate):
                    left_lines.append((abs(near_y - y), candidate))
            description = min(left_lines, default=(0, ""), key=lambda item: item[0])[1]

        plain_context = _plain(context)
        merchant = _merchant(description, context)
        if "saldo" in plain_context or "fatura anterior" in plain_context:
            classification = "card_bill" if "fatura" in plain_context else "ignore"
        elif "pagamento de fatura" in plain_context or "pagamento fatura" in plain_context:
            classification = "card_bill"
        elif "nao concluido" in plain_context or amount == 0:
            classification = "failed"
        elif "estorno" in plain_context or ("uber" in plain_context and re.search(r"\+\s*R?\$", line, re.I)):
            classification = "refund"
        elif "pix recebido" in plain_context or "recebido" in plain_context and "pix" in plain_context:
            classification = "income"
        elif "pix enviado" in plain_context or "transferencia" in plain_context:
            classification = "transfer"
        elif activity_type == "uber_activity":
            classification = "supporting_uber_activity"
        elif merchant and amount > 0 and merchant not in {"Pix", "Transferência"}:
            classification = "expense"
        else:
            classification = "review"

        active_date = max((entry for entry in dates if entry[0] <= y), default=None, key=lambda item: item[0])
        transaction_date = active_date[1] if active_date else None
        near_text = " ".join(
            word.text for _, near_words in nearby for word in sorted(near_words, key=lambda item: item.left)
        )
        time_match = _TIME.search(near_text)
        transaction_time = None
        if time_match:
            transaction_time = f"{int(time_match.group(1)):02d}:{time_match.group(2)}"

        # Do not create ledger entries from uncertain OCR without a date, merchant,
        # and time; retain the row for review in the document instead.
        fingerprint = "|".join((transaction_date or "", transaction_time or "", _plain(merchant or description), str(amount), classification))
        key = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
        transactions.append(ActivityTransaction(
            date=transaction_date,
            time=transaction_time,
            merchant=merchant,
            amount=str(amount),
            classification=classification,
            payment_method=("cartao_credito" if "cartao virtual no credito" in plain_context else "debito") if classification == "expense" else None,
            idempotency_key=key,
            description=description[:160],
        ))

    # Overlapping screenshots repeat rows; the signature is intentionally independent
    # of upload/document id so one bank row becomes one expense.
    unique = {transaction.idempotency_key: transaction for transaction in transactions}
    return list(unique.values())
