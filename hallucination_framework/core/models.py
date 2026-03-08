from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, ConfigDict


class DocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    file_path: str
    document_type: str  # "invoice" | "medical" | "legal" | "generic"
    fields_to_extract: list[str]


class OCRResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_text: str
    word_level: list[dict]  # [{word, bbox, confidence}]
    engine: str


class LLMExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    model_id: str
    extracted_fields: dict[str, str]
    raw_response: str
    logprobs: Optional[dict[str, float]] = None  # token: logprob mapping if available


class FieldScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: str
    value: str
    cross_model_score: float      # 0.0 - 1.0
    ocr_agreement_score: float    # 0.0 - 1.0
    token_confidence_score: float # 0.0 - 1.0
    composite_score: float        # weighted final
    routing_decision: str         # AUTO_APPROVE | HUMAN_REVIEW | REJECT
    flags: list[str]              # e.g. ["low_ocr_agreement", "high_entropy"]


class DocumentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    document_type: str
    field_scores: list[FieldScore]
    document_confidence: float   # mean of field composite scores
    overall_decision: str
    audit_trail: dict
