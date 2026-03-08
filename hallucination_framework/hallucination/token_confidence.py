from __future__ import annotations

import json
import re
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

from core.models import LLMExtractionResult
from hallucination.cross_model import levenshtein_similarity
from llm.ollama_client import OllamaClient
from llm.prompts import build_extraction_prompt

_SAMPLE_TEMPERATURES: list[float] = [0.3, 0.5, 0.7]
_HIGH_VARIANCE_THRESHOLD: float = 0.7
_UNSTABLE_LENGTH_THRESHOLD: float = 15.0

_SYSTEM_PROMPT = (
    "You are a document extraction specialist. "
    "Respond ONLY with a JSON object. No markdown. No explanation."
)


class TokenConfidenceScorer:
    """Method 3: Token-Level Confidence via proxy consistency sampling.

    Ollama does not expose per-token logprobs, so this module proxies confidence
    by running the same single-field extraction 3 times at temperatures
    [0.3, 0.5, 0.7] and measuring how much the outputs agree.
    """

    def __init__(self) -> None:
        self._client = OllamaClient()

    def score(
        self,
        llm_result: LLMExtractionResult,
        field_name: str,
        field_value: str,
    ) -> tuple[float, list[str]]:
        """Compute a proxy confidence score for the given field.

        Args:
            llm_result: The primary extraction result (reused as OCR context).
            field_name: Field being scored.
            field_value: The value produced by the primary extraction.

        Returns:
            (confidence_score, flags) where confidence_score ∈ [0.0, 1.0].
        """
        flags: list[str] = []

        samples = self._collect_samples(llm_result, field_name)

        if not samples:
            return 0.0, ["sampling_failed"]

        # ── Pairwise Levenshtein consistency across 3 samples ────────────
        pairs = [
            (samples[0], samples[1]),
            (samples[1], samples[2]),
            (samples[0], samples[2]),
        ] if len(samples) == 3 else [
            (samples[i], samples[j])
            for i in range(len(samples))
            for j in range(i + 1, len(samples))
        ]

        similarities = [levenshtein_similarity(a, b) for a, b in pairs]
        consistency_score = float(np.mean(similarities)) if similarities else 0.0

        # ── Length variance penalty ───────────────────────────────────────
        lengths = [len(s) for s in samples]
        length_std = float(np.std(lengths))
        length_penalty = min(length_std / 20.0, 0.3)

        # ── Final score ──────────────────────────────────────────────────
        confidence = float(max(0.0, min(1.0, consistency_score - length_penalty)))

        # ── Flags ────────────────────────────────────────────────────────
        if consistency_score < _HIGH_VARIANCE_THRESHOLD:
            flags.append("high_variance_output")
        if length_std > _UNSTABLE_LENGTH_THRESHOLD:
            flags.append("unstable_length")

        return confidence, flags

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _collect_samples(
        self,
        llm_result: LLMExtractionResult,
        field_name: str,
    ) -> list[str]:
        """Run single-field extraction at all 3 sample temperatures in parallel."""
        ocr_text = llm_result.raw_response

        def _one_sample(temp: float) -> tuple[float, str] | None:
            prompt = build_extraction_prompt(ocr_text, [field_name], "generic")
            try:
                raw = self._client.generate(
                    prompt=prompt,
                    system=_SYSTEM_PROMPT,
                    temperature=temp,
                    max_tokens=256,
                )
                return (temp, self._extract_field_value(raw, field_name))
            except Exception:
                return None

        results_map: dict[float, str] = {}
        with ThreadPoolExecutor(max_workers=len(_SAMPLE_TEMPERATURES)) as pool:
            futures = {pool.submit(_one_sample, t): t for t in _SAMPLE_TEMPERATURES}
            for future in as_completed(futures):
                outcome = future.result()
                if outcome is not None:
                    results_map[outcome[0]] = outcome[1]

        # Return samples in original temperature order
        return [results_map[t] for t in _SAMPLE_TEMPERATURES if t in results_map]

    @staticmethod
    def _extract_field_value(raw_response: str, field_name: str) -> str:
        """Parse a single field value from a raw JSON response string."""
        cleaned = re.sub(r"```json\s*|\s*```", "", raw_response).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}") + 1
        if start == -1 or end == 0:
            return ""
        try:
            parsed = json.loads(cleaned[start:end])
            return str(parsed.get(field_name, ""))
        except (json.JSONDecodeError, ValueError):
            return ""
