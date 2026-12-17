"""Stable, upload-agnostic contracts for OCR processing."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class OCRResult:
    text: str
    engine: str
    language: str


@dataclass(frozen=True)
class OCRWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    confidence: float

    @property
    def center_y(self) -> float:
        return self.top + self.height / 2


@dataclass(frozen=True)
class OCRLayout:
    width: int
    height: int
    words: tuple[OCRWord, ...]


@dataclass(frozen=True)
class PaymentCandidate:
    """Payment instrument/method linked to a purchase; never an expense itself."""

    method: str
    amount: Optional[Decimal] = None
    raw_label: Optional[str] = None


@dataclass(frozen=True)
class ReceiptCandidate:
    """One document's purchase candidate and its associated payment candidates."""

    document_type: str
    merchant: Optional[str]
    gross_amount: Optional[Decimal]
    discount_amount: Optional[Decimal]
    purchase_amount: Optional[Decimal]
    discount_validation: Optional[bool]
    currency: str
    purchase_date: Optional[str]
    invoice_number: Optional[str]
    payments: tuple[PaymentCandidate, ...] = field(default_factory=tuple)
    idempotency_key: str = ""
    source_text: str = ""
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def expense_count(self) -> int:
        """The document normalizes to at most one expense, regardless of payments."""
        return int(self.purchase_amount is not None)
