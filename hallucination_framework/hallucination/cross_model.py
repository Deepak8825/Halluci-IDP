from __future__ import annotations

from core.models import LLMExtractionResult


def levenshtein_similarity(a: str, b: str) -> float:
    """Compute normalised Levenshtein similarity between two strings.

    Returns a value in [0.0, 1.0] where 1.0 means identical.
    Implemented with pure Python dynamic programming — no external library.
    """
    a = a.strip().lower()
    b = b.strip().lower()

    if a == b:
        return 1.0
    if not a or not b:
        return 0.0

    len_a, len_b = len(a), len(b)

    # Use two-row DP to save memory
    prev_row = list(range(len_b + 1))
    for i, char_a in enumerate(a):
        curr_row = [i + 1] + [0] * len_b
        for j, char_b in enumerate(b):
            cost = 0 if char_a == char_b else 1
            curr_row[j + 1] = min(
                curr_row[j] + 1,          # insertion
                prev_row[j + 1] + 1,      # deletion
                prev_row[j] + cost,       # substitution
            )
        prev_row = curr_row

    edit_distance = prev_row[len_b]
    max_len = max(len_a, len_b)
    return max(0.0, 1.0 - edit_distance / max_len)


class CrossModelVerifier:
    """Method 1: Cross-Model Verification.

    Compares field values extracted by multiple LLM calls and derives a
    consensus agreement score using pairwise Levenshtein similarity.
    """

    def score(
        self,
        extractions: list[LLMExtractionResult],
        field_name: str,
    ) -> tuple[float, list[str]]:
        """Compute agreement score and flags for a single field.

        Args:
            extractions: One LLMExtractionResult per model call.
            field_name: The field whose values are being compared.

        Returns:
            (agreement_score, flags) where agreement_score ∈ [0.0, 1.0].
        """
        if not extractions:
            return 0.0, ["no_extractions"]

        values: list[str] = [
            ext.extracted_fields.get(field_name, "").strip()
            for ext in extractions
        ]

        if len(values) == 1:
            # Only one model — can't do pairwise comparison; trust it fully
            return 1.0, []

        # Pairwise similarities
        pairwise_scores: list[float] = []
        flags: list[str] = []

        for i in range(len(values)):
            for j in range(i + 1, len(values)):
                sim = levenshtein_similarity(values[i], values[j])
                pairwise_scores.append(sim)

        agreement_score = sum(pairwise_scores) / len(pairwise_scores)

        # Detect outliers: any model whose average similarity to all others < 0.5
        for idx, val in enumerate(values):
            others = [values[k] for k in range(len(values)) if k != idx]
            avg_sim = sum(levenshtein_similarity(val, o) for o in others) / len(others)
            if avg_sim < 0.5:
                model_id = extractions[idx].model_id if idx < len(extractions) else f"model_{idx}"
                flags.append(f"model_{idx}_outlier")

        return float(max(0.0, min(1.0, agreement_score))), flags
