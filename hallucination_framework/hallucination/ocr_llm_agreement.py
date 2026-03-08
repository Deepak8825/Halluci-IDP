from __future__ import annotations

import re

from core.models import OCRResult

# Keywords that identify numeric / ID-style fields
_NUMERIC_KEYWORDS: frozenset[str] = frozenset(
    ["amount", "total", "price", "number", "id", "date", "qty", "count", "rate"]
)

# OCR confidence threshold below which source tokens are considered unreliable
_LOW_OCR_CONFIDENCE_THRESHOLD: float = 0.6


def jaccard_similarity(set_a: set[str], set_b: set[str]) -> float:
    """Compute Jaccard similarity between two token sets.

    Returns 0.0 if both sets are empty.
    """
    if not set_a and not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union > 0 else 0.0


def is_numeric_field(field_name: str) -> bool:
    """Return True if the field name contains a numeric / ID-related keyword."""
    lower = field_name.lower()
    return any(kw in lower for kw in _NUMERIC_KEYWORDS)


def _normalise_numeric(value: str) -> str:
    """Strip currency symbols, commas, and spaces for numeric comparison."""
    return re.sub(r"[\$£€, ]", "", value).strip()


class OCRLLMAgreementScorer:
    """Method 2: OCR–LLM Agreement Scoring.

    Measures how well the LLM-extracted value is grounded in the OCR source text.
    """

    def score(
        self,
        llm_value: str,
        ocr_result: OCRResult,
        field_name: str,
    ) -> tuple[float, list[str]]:
        """Compute agreement score between the LLM value and OCR source.

        Args:
            llm_value: The value extracted by the LLM for this field.
            ocr_result: Full OCR result including raw_text and word_level.
            field_name: Name of the field (used to detect numeric fields).

        Returns:
            (agreement_score, flags) where agreement_score ∈ [0.0, 1.0].
        """
        flags: list[str] = []
        llm_value = llm_value.strip()

        # Empty LLM value — cannot verify
        if not llm_value:
            return 0.0, ["empty_llm_value"]

        raw_text = ocr_result.raw_text

        # ── Numeric field: strict exact-match after normalisation ──────────
        if is_numeric_field(field_name):
            norm_llm = _normalise_numeric(llm_value)
            norm_ocr = _normalise_numeric(raw_text)
            if norm_llm and norm_llm in norm_ocr:
                score = 1.0
            else:
                score = 0.0
                flags.append("numeric_mismatch")
            score = self._apply_ocr_confidence_check(
                llm_value, ocr_result, score, flags
            )
            return float(max(0.0, min(1.0, score))), flags

        # ── Verbatim substring check ────────────────────────────────────────
        if llm_value in raw_text:
            base_score = 1.0
        else:
            # Fall back to token-level Jaccard similarity
            llm_tokens = set(llm_value.lower().split())
            ocr_tokens = set(raw_text.lower().split())
            base_score = jaccard_similarity(llm_tokens, ocr_tokens)

            # If the LLM value is entirely absent from OCR text → fabricated
            if base_score == 0.0:
                flags.append("fabricated_value")

        base_score = self._apply_ocr_confidence_check(
            llm_value, ocr_result, base_score, flags
        )

        return float(max(0.0, min(1.0, base_score))), flags

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _apply_ocr_confidence_check(
        llm_value: str,
        ocr_result: OCRResult,
        current_score: float,
        flags: list[str],
    ) -> float:
        """Penalise score if matching words had low OCR source confidence."""
        llm_tokens_lower = set(llm_value.lower().split())

        low_conf_words = [
            entry
            for entry in ocr_result.word_level
            if entry["word"].lower() in llm_tokens_lower
            and entry["confidence"] < _LOW_OCR_CONFIDENCE_THRESHOLD
        ]

        if low_conf_words:
            flags.append("low_ocr_source_confidence")
            # Penalise proportionally to the fraction of low-confidence matches
            total_matching = sum(
                1
                for entry in ocr_result.word_level
                if entry["word"].lower() in llm_tokens_lower
            )
            if total_matching > 0:
                penalty = 0.2 * (len(low_conf_words) / total_matching)
                current_score = max(0.0, current_score - penalty)

        return current_score
