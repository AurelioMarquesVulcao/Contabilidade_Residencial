"""Local OCR adapter. No network or paid API calls are made."""

import shutil
import subprocess
import csv
import io
from typing import Optional

from .models import OCRLayout, OCRResult, OCRWord


class OCRUnavailableError(RuntimeError):
    """Raised when the optional local Tesseract executable is unavailable."""


class TesseractOCR:
    def __init__(self, language: str = "por+eng", timeout_seconds: int = 30):
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.language = language
        self.timeout_seconds = timeout_seconds

    def extract(self, image_bytes: bytes, *, image_format: Optional[str] = None) -> OCRResult:
        if not image_bytes:
            raise ValueError("image_bytes cannot be empty")
        executable = shutil.which("tesseract")
        if executable is None:
            raise OCRUnavailableError("Tesseract não encontrado; instale-o localmente para habilitar OCR")
        # Tesseract accepts image data on stdin with the `stdin` input name.
        # Retail receipts are narrow, continuous text blocks; Tesseract's default
        # page segmentation often treats them as sparse fragments and misses totals.
        command = [executable, "stdin", "stdout", "-l", self.language, "--psm", "6"]
        if image_format:
            command.extend(["--dpi", "300"])
        completed = subprocess.run(
            command,
            input=image_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=self.timeout_seconds,
            check=False,
        )
        if completed.returncode:
            detail = completed.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Tesseract falhou (código {completed.returncode}): {detail}")
        return OCRResult(
            text=completed.stdout.decode("utf-8", errors="replace").strip(),
            engine="tesseract",
            language=self.language,
        )

    def extract_layout(self, image_bytes: bytes) -> OCRLayout:
        """Return word boxes for screenshots whose amounts must be tied to rows."""
        if not image_bytes:
            raise ValueError("image_bytes cannot be empty")
        executable = shutil.which("tesseract")
        if executable is None:
            raise OCRUnavailableError("Tesseract não encontrado; instale-o localmente para habilitar OCR")
        command = [executable, "stdin", "stdout", "-l", self.language, "--psm", "11", "tsv"]
        completed = subprocess.run(
            command,
            input=image_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=self.timeout_seconds,
            check=False,
        )
        if completed.returncode:
            detail = completed.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Tesseract layout falhou (código {completed.returncode}): {detail}")
        reader = csv.DictReader(io.StringIO(completed.stdout.decode("utf-8", errors="replace")), delimiter="\t")
        width = height = 0
        words = []
        for row in reader:
            try:
                level = int(row["level"])
                if level == 1:
                    width, height = int(row["width"]), int(row["height"])
                elif level == 5 and row["text"].strip():
                    confidence = float(row["conf"])
                    if confidence >= 0:
                        words.append(OCRWord(
                            text=row["text"].strip(),
                            left=int(row["left"]), top=int(row["top"]),
                            width=int(row["width"]), height=int(row["height"]),
                            confidence=confidence,
                        ))
            except (KeyError, TypeError, ValueError):
                continue
        return OCRLayout(width=width, height=height, words=tuple(words))
