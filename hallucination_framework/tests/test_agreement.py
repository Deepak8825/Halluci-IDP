"""tests/test_agreement.py — tests for OCRLLMAgreementScorer."""
from __future__ import annotations

import pytest

from core.models import OCRResult
from hallucination.ocr_llm_agreement import (
    OCRLLMAgreementScorer,
    jaccard_similarity,
    is_numeric_field,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ocr(raw_text: str, words: list[tuple[str, float]]) -> OCRResult:
    """Build an OCRResult from raw text and (word, confidence) pairs."""
    word_level = [
        {
            "word": w,
            "bbox": {"left": 0, "top": 0, "width": 50, "height": 20},
            "confidence": c,
        }
        for w, c in words
    ]
    return OCRResult(raw_text=raw_text, word_level=word_level, engine="tesseract")


# ---------------------------------------------------------------------------
# jaccard_similarity
# ---------------------------------------------------------------------------

class TestJaccardSimilarity:
    def test_identical_sets(self) -> None:
        s = {"a", "b", "c"}
        assert jaccard_similarity(s, s) == pytest.approx(1.0)

    def test_disjoint_sets(self) -> None:
        assert jaccard_similarity({"a"}, {"b"}) == pytest.approx(0.0)

    def test_partial_overlap(self) -> None:
        a = {"a", "b", "c"}
        b = {"b", "c", "d"}
        # intersection=2, union=4
        assert jaccard_similarity(a, b) == pytest.approx(0.5)

    def test_empty_sets(self) -> None:
        assert jaccard_similarity(set(), set()) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# is_numeric_field
# ---------------------------------------------------------------------------

class TestIsNumericField:
    @pytest.mark.parametrize(
        "field_name",
        ["total_amount", "invoice_number", "unit_price", "date", "qty", "count", "rate"],
    )
    def test_numeric_fields(self, field_name: str) -> None:
        assert is_numeric_field(field_name) is True

    @pytest.mark.parametrize(
        "field_name",
        ["vendor_name", "description", "address", "category"],
    )
    def test_non_numeric_fields(self, field_name: str) -> None:
        assert is_numeric_field(field_name) is False


# ---------------------------------------------------------------------------
# OCRLLMAgreementScorer.score()
# ---------------------------------------------------------------------------

class TestOCRLLMAgreementScorer:
    def setup_method(self) -> None:
        self.scorer = OCRLLMAgreementScorer()

    # ── Exact match ──────────────────────────────────────────────────────────
    def test_exact_match_returns_high_score(self) -> None:
        ocr = _make_ocr(
            "Invoice Number INV-2024-001 Total Amount $500",
            [
                ("Invoice", 0.95), ("Number", 0.95),
                ("INV-2024-001", 0.92), ("Total", 0.90),
                ("Amount", 0.90), ("$500", 0.91),
            ],
        )
        score, flags = self.scorer.score("INV-2024-001", ocr, "invoice_number")
        assert score == pytest.approx(1.0, abs=0.2)
        assert "fabricated_value" not in flags

    # ── Complete fabrication ─────────────────────────────────────────────────
    def test_fabricated_value_returns_low_score_and_flag(self) -> None:
        # Use a non-numeric field name so the non-numeric path is taken;
        # "invoice_number" contains keyword "number" and triggers numeric path.
        ocr = _make_ocr(
            "Vendor Acme Corporation issued document",
            [("Vendor", 0.95), ("Acme", 0.95), ("Corporation", 0.92),
             ("issued", 0.90), ("document", 0.90)],
        )
        score, flags = self.scorer.score("FabricatedCompanyXYZ", ocr, "vendor_name")
        assert score == pytest.approx(0.0, abs=0.15)
        assert "fabricated_value" in flags

    # ── Numeric mismatch ─────────────────────────────────────────────────────
    def test_numeric_mismatch_returns_zero_and_flag(self) -> None:
        ocr = _make_ocr(
            "Total Amount 500.00",
            [("Total", 0.95), ("Amount", 0.95), ("500.00", 0.93)],
        )
        score, flags = self.scorer.score("999.99", ocr, "total_amount")
        assert score == pytest.approx(0.0, abs=0.01)
        assert "numeric_mismatch" in flags

    # ── Numeric exact match ──────────────────────────────────────────────────
    def test_numeric_exact_match(self) -> None:
        ocr = _make_ocr(
            "Total Amount $500.00",
            [("Total", 0.95), ("Amount", 0.95), ("$500.00", 0.93)],
        )
        score, flags = self.scorer.score("500.00", ocr, "total_amount")
        assert score > 0.5
        assert "numeric_mismatch" not in flags

    # ── Low OCR source confidence ────────────────────────────────────────────
    def test_low_ocr_confidence_adds_flag(self) -> None:
        ocr = _make_ocr(
            "vendor Acme Corp",
            [("vendor", 0.3), ("Acme", 0.2), ("Corp", 0.25)],
        )
        score, flags = self.scorer.score("Acme Corp", ocr, "vendor_name")
        assert "low_ocr_source_confidence" in flags

    # ── Empty LLM value ──────────────────────────────────────────────────────
    def test_empty_llm_value(self) -> None:
        ocr = _make_ocr("some text", [("some", 0.9), ("text", 0.9)])
        score, flags = self.scorer.score("", ocr, "vendor_name")
        assert score == pytest.approx(0.0)
        assert "empty_llm_value" in flags
