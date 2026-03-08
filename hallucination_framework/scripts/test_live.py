"""
scripts/test_live.py — manual end-to-end test when Ollama is actually running.

Run this ONLY when Ollama is running locally:
  1. ollama serve           (terminal 1)
  2. ollama pull llama3.1   (terminal 1 — first time only)
  3. python scripts/test_live.py  (terminal 2)

This is NOT part of the pytest suite.
"""
from __future__ import annotations

import sys
import os

# Ensure the hallucination_framework package root is on sys.path
_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from llm.ollama_client import OllamaClient
from llm.extractor import LLMExtractor
from core.models import OCRResult
from hallucination.ocr_llm_agreement import OCRLLMAgreementScorer
from tests.fixtures.generator import get_fixture


def main() -> None:
    print("=== Ollama Live Test ===\n")

    client = OllamaClient()

    # 1. Check server
    if not client.is_running():
        print("Ollama is not running. Start with: ollama serve")
        sys.exit(1)

    models = client.list_models()
    print(f"Ollama running. Models available: {models}\n")

    if not any("llama3" in m for m in models):
        print("llama3.1 not found. Run: ollama pull llama3.1")
        sys.exit(1)

    # 2. Simple extraction test
    extractor = LLMExtractor(temperature=0.0)
    fixture = get_fixture("invoice")

    result = extractor.extract(
        ocr_text=fixture.ocr_text,
        fields_to_extract=list(fixture.ground_truth.keys()),
        doc_type="invoice",
        doc_id="live-test-001",
    )

    print("=== Extraction Result ===")
    for field, value in result.extracted_fields.items():
        expected = fixture.ground_truth.get(field, "?")
        match = "PASS" if value.strip() == expected.strip() else "FAIL"
        print(f"  [{match}] {field}: got='{value}'  expected='{expected}'")

    # 3. OCR agreement scoring
    print("\n=== OCR-LLM Agreement Scores ===")
    scorer = OCRLLMAgreementScorer()
    ocr = OCRResult(
        raw_text=fixture.ocr_text,
        word_level=fixture.word_level,
        engine="tesseract",
    )
    for field, value in result.extracted_fields.items():
        score, flags = scorer.score(value, ocr, field)
        print(f"  {field}: score={score:.2f}  flags={flags}")


if __name__ == "__main__":
    main()
