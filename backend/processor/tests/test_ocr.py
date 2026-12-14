import subprocess
import unittest
from unittest.mock import patch

from processor.ocr import OCRUnavailableError, TesseractOCR


class TesseractOCRTests(unittest.TestCase):
    @patch("processor.ocr.subprocess.run")
    @patch("processor.ocr.shutil.which", return_value="/usr/bin/tesseract")
    def test_uses_local_tesseract_with_timeout(self, _which, run):
        run.return_value = subprocess.CompletedProcess([], 0, b"TOTAL R$ 10,00\n", b"")
        result = TesseractOCR(timeout_seconds=7).extract(b"synthetic-image-bytes")
        self.assertEqual(result.text, "TOTAL R$ 10,00")
        self.assertEqual(result.engine, "tesseract")
        self.assertEqual(run.call_args.kwargs["input"], b"synthetic-image-bytes")
        self.assertEqual(run.call_args.kwargs["timeout"], 7)

    @patch("processor.ocr.shutil.which", return_value=None)
    def test_reports_missing_optional_dependency(self, _which):
        with self.assertRaises(OCRUnavailableError):
            TesseractOCR().extract(b"synthetic-image-bytes")

    def test_rejects_empty_input(self):
        with self.assertRaises(ValueError):
            TesseractOCR().extract(b"")


if __name__ == "__main__":
    unittest.main()
