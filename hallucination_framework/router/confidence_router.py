from __future__ import annotations

from core.models import FieldScore
import core.config as config

_AUTO_APPROVE = "AUTO_APPROVE"
_HUMAN_REVIEW = "HUMAN_REVIEW"
_REJECT = "REJECT"


class ConfidenceRouter:
    """Routes fields and documents to AUTO_APPROVE, HUMAN_REVIEW, or REJECT
    based on composite confidence scores."""

    def route_field(self, composite_score: float) -> str:
        """Map a single field's composite score to a routing decision.

        Args:
            composite_score: Calibrated composite score in [0.0, 1.0].

        Returns:
            "AUTO_APPROVE", "HUMAN_REVIEW", or "REJECT".
        """
        if composite_score >= config.THRESHOLD_AUTO_APPROVE:
            return _AUTO_APPROVE
        elif composite_score >= config.THRESHOLD_HUMAN_REVIEW:
            return _HUMAN_REVIEW
        else:
            return _REJECT

    def route_document(self, field_scores: list[FieldScore]) -> str:
        """Determine document-level routing from individual field decisions.

        Rules:
        - If ANY field is REJECT → document = REJECT
        - If ≥ 30% of fields are HUMAN_REVIEW → document = HUMAN_REVIEW
        - Otherwise → AUTO_APPROVE

        Args:
            field_scores: Scored fields with routing_decision set.

        Returns:
            "AUTO_APPROVE", "HUMAN_REVIEW", or "REJECT".
        """
        if not field_scores:
            return _REJECT

        decisions = [fs.routing_decision for fs in field_scores]

        if _REJECT in decisions:
            return _REJECT

        review_count = decisions.count(_HUMAN_REVIEW)
        review_fraction = review_count / len(decisions)

        if review_fraction >= 0.30:
            return _HUMAN_REVIEW

        return _AUTO_APPROVE
