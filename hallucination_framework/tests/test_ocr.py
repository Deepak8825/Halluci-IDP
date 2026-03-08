"""tests/test_ocr.py — tests for the OCREngine."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from ocr.engine import OCREngine, OCRResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_tesseract_data(
    words: list[str],
    confs: list[float],
) -> dict:
    """Build a minimal image_to_data output dict."""
    n = len(words)
    return {
        "text": words,
        "conf": confs,
        "left": [10] * n,
        "top": [10] * n,
        "width": [50] * n,
        "height": [20] * n,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestOCREngine:
    """Unit tests for OCREngine.run()."""

    @patch("ocr.engine.pytesseract.image_to_string")
    @patch("ocr.engine.pytesseract.image_to_data")
    @patch("ocr.engine.ImagePreprocessor.preprocess")
    def test_run_returns_valid_ocr_result(
        self,
        mock_preprocess: MagicMock,
        mock_to_data: MagicMock,
        mock_to_string: MagicMock,
    ) -> None:
        """OCREngine.run() should return a valid OCRResult structure."""
        mock_preprocess.return_value = MagicMock()  # fake PIL image
        mock_to_string.return_value = "Invoice 12345 Total $500"
        mock_to_data.return_value = _make_tesseract_data(
            ["Invoice", "12345", "Total", "$500"],
            [95.0, 90.0, 88.0, 92.0],
        )

        engine = OCREngine()
        result = engine.run("/fake/path/invoice.png")

        assert isinstance(result, OCRResult)
        assert result.engine == "tesseract"
        assert "Invoice" in result.raw_text or result.raw_text == "Invoice 12345 Total $500"
        assert len(result.word_level) == 4

    @patch("ocr.engine.pytesseract.image_to_string")
    @patch("ocr.engine.pytesseract.image_to_data")
    @patch("ocr.engine.ImagePreprocessor.preprocess")
    def test_run_word_level_has_required_keys(
        self,
        mock_preprocess: MagicMock,
        mock_to_data: MagicMock,
        mock_to_string: MagicMock,
    ) -> None:
        """Each word_level entry must contain 'word', 'bbox', and 'confidence'."""
        mock_preprocess.return_value = MagicMock()
        mock_to_string.return_value = "hello world"
        mock_to_data.return_value = _make_tesseract_data(
            ["hello", "world"], [80.0, 85.0]
        )

        engine = OCREngine()
        result = engine.run("/fake/path/doc.png")

        for entry in result.word_level:
            assert "word" in entry
            assert "bbox" in entry
            assert "confidence" in entry
            assert 0.0 <= entry["confidence"] <= 1.0

    @patch("ocr.engine.pytesseract.image_to_string")
    @patch("ocr.engine.pytesseract.image_to_data")
    @patch("ocr.engine.ImagePreprocessor.preprocess")
    def test_run_filters_empty_tokens(
        self,
        mock_preprocess: MagicMock,
        mock_to_data: MagicMock,
        mock_to_string: MagicMock,
    ) -> None:
        """Empty text tokens (whitespace) must not appear in word_level."""
        mock_preprocess.return_value = MagicMock()
        mock_to_string.return_value = "abc def"
        mock_to_data.return_value = _make_tesseract_data(
            ["abc", "  ", "", "def"], [70.0, -1.0, -1.0, 75.0]
        )

        engine = OCREngine()
        result = engine.run("/fake/path/doc.png")

        words = [entry["word"] for entry in result.word_level]
        assert "" not in words
        assert "  " not in words

    @patch("ocr.engine.pytesseract.image_to_string")
    @patch("ocr.engine.pytesseract.image_to_data")
    @patch("ocr.engine.ImagePreprocessor.preprocess")
    def test_get_word_confidence_map(
        self,
        mock_preprocess: MagicMock,
        mock_to_data: MagicMock,
        mock_to_string: MagicMock,
    ) -> None:
        """get_word_confidence_map should return averaged confidences per word."""
        mock_preprocess.return_value = MagicMock()
        mock_to_string.return_value = "total total amount"
        mock_to_data.return_value = _make_tesseract_data(
            ["total", "total", "amount"],
            [80.0, 60.0, 90.0],
        )

        engine = OCREngine()
        result = engine.run("/fake/path/doc.png")
        conf_map = OCREngine.get_word_confidence_map(result)

        assert "total" in conf_map
        assert "amount" in conf_map
        assert abs(conf_map["total"] - 0.70) < 0.01   # (0.8+0.6)/2
        assert abs(conf_map["amount"] - 0.90) < 0.01

    @patch("ocr.engine.ImagePreprocessor.preprocess")
    def test_run_raises_ocr_failed_error_on_tesseract_exception(
        self,
        mock_preprocess: MagicMock,
    ) -> None:
        """OCREngine.run() should raise OCRFailedError when tesseract throws."""
        from core.exceptions import OCRFailedError
        import pytesseract

        mock_preprocess.return_value = MagicMock()

        with patch(
            "ocr.engine.pytesseract.image_to_string",
            side_effect=pytesseract.TesseractNotFoundError(),
        ):
            engine = OCREngine()
            with pytest.raises(OCRFailedError):
                engine.run("/fake/path/doc.png")
