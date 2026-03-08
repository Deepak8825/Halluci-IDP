from __future__ import annotations

import json
import re

from core.models import LLMExtractionResult
from core.config import settings
from llm.ollama_client import OllamaClient
from llm.prompts import build_extraction_prompt

_SYSTEM_PROMPT = (
    "You are a document extraction specialist. "
    "Extract ONLY values that exist verbatim or near-verbatim in the provided text. "
    "Never invent or assume values. "
    "Respond ONLY with a valid JSON object. No explanation. No markdown. No preamble."
)


class LLMExtractor:
    """Extracts structured fields from OCR text using a local Ollama model.

    Replaces the Anthropic SDK extractor entirely.
    """

    def __init__(self, temperature: float = 0.0) -> None:
        self.client = OllamaClient()
        self.model = settings.OLLAMA_MODEL
        self.temperature = temperature

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def extract(
        self,
        ocr_text: str,
        fields_to_extract: list[str],
        doc_type: str,
        doc_id: str,
    ) -> LLMExtractionResult:
        """Call the local Ollama model to extract the requested fields.

        Args:
            ocr_text: Raw OCR transcript.
            fields_to_extract: Field names to pull from the document.
            doc_type: Document category (invoice / medical / legal / generic).
            doc_id: Identifier of the source document (for tracing).

        Returns:
            LLMExtractionResult with extracted_fields, raw_response, and metadata.
        """
        user_prompt = build_extraction_prompt(ocr_text, fields_to_extract, doc_type)

        raw_response = self.client.generate(
            prompt=user_prompt,
            system=_SYSTEM_PROMPT,
            temperature=self.temperature,
            max_tokens=1024,
        )

        extracted_fields = self._parse_json_response(raw_response, fields_to_extract)

        return LLMExtractionResult(
            doc_id=doc_id,
            model_id=self.model,
            extracted_fields=extracted_fields,
            raw_response=raw_response,
            logprobs=None,  # Ollama does not expose logprobs
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_json_response(
        response: str,
        fields: list[str],
    ) -> dict[str, str]:
        """Safely parse JSON from Ollama LLM response.

        Handles common Ollama output quirks:
          - JSON wrapped in ```json ... ``` markdown fences
          - Leading/trailing whitespace or explanation text
          - Partial JSON (missing fields)
        """
        # Strip markdown fences
        cleaned = re.sub(r"```json\s*|\s*```", "", response).strip()

        # Find the outermost JSON object boundaries
        start = cleaned.find("{")
        end = cleaned.rfind("}") + 1

        if start == -1 or end == 0:
            return {f: "" for f in fields}

        json_str = cleaned[start:end]

        try:
            parsed = json.loads(json_str)
            if not isinstance(parsed, dict):
                return {f: "" for f in fields}
            return {f: str(parsed.get(f, "")) for f in fields}
        except json.JSONDecodeError:
            return {f: "" for f in fields}
