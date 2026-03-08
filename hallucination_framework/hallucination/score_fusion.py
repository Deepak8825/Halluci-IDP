from __future__ import annotations

import math

from core.models import FieldScore
from core.exceptions import ScoreFusionError


class ScoreFusionEngine:
    """Combines the three hallucination scores into a single calibrated composite."""

    def fuse(
        self,
        cross_model_score: float,
        ocr_agreement_score: float,
        token_confidence_score: float,
        weights: tuple[float, float, float] = (0.35, 0.40, 0.25),
    ) -> float:
        """Compute a calibrated composite score from three individual scores.

        Steps:
        1. Validate inputs are in [0.0, 1.0].
        2. Compute weighted linear combination.
        3. Apply Platt-style sigmoid calibration: 1 / (1 + exp(-10 * (raw - 0.5))).
        4. Clamp result to [0.0, 1.0].

        Args:
            cross_model_score: Agreement score from cross-model verification.
            ocr_agreement_score: Score from OCR–LLM agreement module.
            token_confidence_score: Proxy confidence from token sampling.
            weights: (w_cross, w_ocr, w_token) — must sum to 1.0.

        Returns:
            Calibrated composite score in [0.0, 1.0].

        Raises:
            ScoreFusionError: If weights do not sum to 1.0 (±0.01 tolerance).
        """
        w1, w2, w3 = weights
        if abs(w1 + w2 + w3 - 1.0) > 0.01:
            raise ScoreFusionError(
                f"Weights must sum to 1.0, got {w1 + w2 + w3:.4f}"
            )

        # Clamp inputs
        s1 = max(0.0, min(1.0, cross_model_score))
        s2 = max(0.0, min(1.0, ocr_agreement_score))
        s3 = max(0.0, min(1.0, token_confidence_score))

        raw = w1 * s1 + w2 * s2 + w3 * s3

        # Platt-style sigmoid calibration
        calibrated = 1.0 / (1.0 + math.exp(-10.0 * (raw - 0.5)))

        return float(max(0.0, min(1.0, calibrated)))

    def fuse_document(self, field_scores: list[FieldScore]) -> float:
        """Compute harmonic mean of field composite scores.

        Harmonic mean penalises documents where even a single field has a
        very low composite score.

        Args:
            field_scores: List of scored fields for a document.

        Returns:
            Document-level confidence in [0.0, 1.0].
            Returns 0.0 if field_scores is empty.
        """
        if not field_scores:
            return 0.0

        scores = [max(1e-9, fs.composite_score) for fs in field_scores]
        n = len(scores)
        harmonic_mean = n / sum(1.0 / s for s in scores)
        return float(max(0.0, min(1.0, harmonic_mean)))
