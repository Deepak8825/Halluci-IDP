"""tests/test_fusion.py — tests for ScoreFusionEngine."""
from __future__ import annotations

import pytest

from core.models import FieldScore
from hallucination.score_fusion import ScoreFusionEngine
from core.exceptions import ScoreFusionError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_field_score(composite: float, decision: str = "AUTO_APPROVE") -> FieldScore:
    return FieldScore(
        field_name="test_field",
        value="test_value",
        cross_model_score=composite,
        ocr_agreement_score=composite,
        token_confidence_score=composite,
        composite_score=composite,
        routing_decision=decision,
        flags=[],
    )


# ---------------------------------------------------------------------------
# ScoreFusionEngine.fuse()
# ---------------------------------------------------------------------------

class TestScoreFusionEngineFuse:
    def setup_method(self) -> None:
        self.engine = ScoreFusionEngine()

    def test_all_ones_returns_high_score(self) -> None:
        score = self.engine.fuse(1.0, 1.0, 1.0)
        assert score > 0.95

    def test_all_zeros_returns_low_score(self) -> None:
        score = self.engine.fuse(0.0, 0.0, 0.0)
        assert score < 0.05

    def test_score_is_clamped_to_unit_interval(self) -> None:
        score = self.engine.fuse(1.0, 1.0, 1.0)
        assert 0.0 <= score <= 1.0
        score = self.engine.fuse(0.0, 0.0, 0.0)
        assert 0.0 <= score <= 1.0

    def test_invalid_weights_raise_error(self) -> None:
        with pytest.raises(ScoreFusionError):
            self.engine.fuse(0.5, 0.5, 0.5, weights=(0.5, 0.5, 0.5))

    def test_calibration_is_monotonic(self) -> None:
        """Higher raw score must produce higher calibrated score."""
        low = self.engine.fuse(0.2, 0.2, 0.2)
        mid = self.engine.fuse(0.5, 0.5, 0.5)
        high = self.engine.fuse(0.8, 0.8, 0.8)
        assert low < mid < high

    def test_boundary_values(self) -> None:
        """Test boundary inputs produce valid outputs."""
        for val in [0.0, 0.5, 1.0]:
            score = self.engine.fuse(val, val, val)
            assert 0.0 <= score <= 1.0

    def test_custom_weights_accepted(self) -> None:
        """Custom weights summing to 1.0 should be accepted."""
        score = self.engine.fuse(0.7, 0.8, 0.9, weights=(0.5, 0.3, 0.2))
        assert 0.0 <= score <= 1.0


# ---------------------------------------------------------------------------
# ScoreFusionEngine.fuse_document()
# ---------------------------------------------------------------------------

class TestScoreFusionDocumentHarmonicMean:
    def setup_method(self) -> None:
        self.engine = ScoreFusionEngine()

    def test_all_perfect_fields(self) -> None:
        fields = [_make_field_score(1.0) for _ in range(5)]
        doc_score = self.engine.fuse_document(fields)
        assert doc_score == pytest.approx(1.0, abs=0.01)

    def test_single_bad_field_penalises_document(self) -> None:
        """A single low-score field should lower the document score noticeably."""
        fields = [_make_field_score(0.95) for _ in range(4)]
        fields.append(_make_field_score(0.10))  # one bad field
        doc_score = self.engine.fuse_document(fields)
        # Harmonic mean is dragged down by the weak field
        assert doc_score < 0.70

    def test_empty_field_list_returns_zero(self) -> None:
        assert self.engine.fuse_document([]) == pytest.approx(0.0)

    def test_document_score_is_lower_than_arithmetic_mean_for_skewed_input(self) -> None:
        """Harmonic mean is always ≤ arithmetic mean for positive numbers."""
        fields = [_make_field_score(s) for s in [0.9, 0.9, 0.9, 0.1]]
        arithmetic_mean = sum(f.composite_score for f in fields) / len(fields)
        harmonic = self.engine.fuse_document(fields)
        assert harmonic <= arithmetic_mean + 1e-9
