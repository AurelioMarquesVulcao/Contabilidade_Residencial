"""Local OCR adapter. No network or paid API calls are made."""

import shutil
import subprocess
from typing import Optional

from .models import OCRResult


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
        command = [executable, "stdin", "stdout", "-l", self.language]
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
