from __future__ import annotations

import pytesseract
from PIL import Image

from core.models import OCRResult
from core.exceptions import OCRFailedError
from ocr.preprocessor import ImagePreprocessor


class OCREngine:
    """Runs Tesseract OCR on an image or PDF page and returns structured results."""

    def __init__(self) -> None:
        self._preprocessor = ImagePreprocessor()

    def run(self, file_path: str) -> OCRResult:
        """Run OCR on the given file and return an OCRResult.

        Args:
            file_path: Local path to a PDF or image file.

        Returns:
            OCRResult with raw_text, word_level details, and engine name.

        Raises:
            OCRFailedError: If tesseract cannot process the file.
        """
        try:
            img = self._preprocessor.preprocess(file_path)
        except Exception as exc:
            raise OCRFailedError(file_path, f"Preprocessing failed: {exc}") from exc

        try:
            raw_text: str = pytesseract.image_to_string(img)
            data = pytesseract.image_to_data(
                img, output_type=pytesseract.Output.DICT
            )
        except Exception as exc:
            raise OCRFailedError(file_path, f"Tesseract error: {exc}") from exc

        word_level: list[dict] = self._build_word_level(data)

        return OCRResult(
            raw_text=raw_text,
            word_level=word_level,
            engine="tesseract",
        )

    @staticmethod
    def _build_word_level(data: dict) -> list[dict]:
        """Convert pytesseract image_to_data output dict to word-level list."""
        word_level = []
        n = len(data["text"])
        for i in range(n):
            text = data["text"][i].strip()
            if not text:
                continue
            conf_raw = data["conf"][i]
            try:
                conf_val = float(conf_raw)
            except (ValueError, TypeError):
                conf_val = -1.0

            # tesseract reports confidence 0–100; normalise to 0.0–1.0
            # -1 means no OCR was done for that token
            confidence = max(conf_val / 100.0, 0.0) if conf_val >= 0 else 0.0

            word_level.append(
                {
                    "word": text,
                    "bbox": {
                        "left": data["left"][i],
                        "top": data["top"][i],
                        "width": data["width"][i],
                        "height": data["height"][i],
                    },
                    "confidence": confidence,
                }
            )
        return word_level

    @staticmethod
    def get_word_confidence_map(ocr_result: OCRResult) -> dict[str, float]:
        """Return a mapping of unique word → average OCR confidence (0.0–1.0).

        Words are compared case-insensitively; the returned keys preserve the
        first occurrence casing.
        """
        totals: dict[str, float] = {}
        counts: dict[str, int] = {}

        for entry in ocr_result.word_level:
            word_lower = entry["word"].lower()
            totals[word_lower] = totals.get(word_lower, 0.0) + entry["confidence"]
            counts[word_lower] = counts.get(word_lower, 0) + 1

        return {word: totals[word] / counts[word] for word in totals}
