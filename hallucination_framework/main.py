from __future__ import annotations

import asyncio
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.endpoints import router
from core.models import DocumentInput, DocumentResult, FieldScore, LLMExtractionResult, OCRResult
from core.exceptions import HallucinationFrameworkError
import core.config as config
from ocr.engine import OCREngine
from llm.extractor import LLMExtractor
from hallucination.cross_model import CrossModelVerifier
from hallucination.ocr_llm_agreement import OCRLLMAgreementScorer
from hallucination.token_confidence import TokenConfidenceScorer
from hallucination.score_fusion import ScoreFusionEngine
from router.confidence_router import ConfidenceRouter
from audit.logger import get_audit_logger

# ── FastAPI application ────────────────────────────────────────────────────────

app = FastAPI(title="Hallucination Framework IDP", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

# ── Serve the Phase 4 frontend ────────────────────────────────────────────────

_frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")

@app.get("/", include_in_schema=False)
def serve_frontend() -> FileResponse:
    return FileResponse(os.path.join(_frontend_dir, "index.html"))

app.mount("/frontend", StaticFiles(directory=_frontend_dir), name="frontend")

# ── Thread-pool for running blocking calls inside async methods ───────────────

_executor = ThreadPoolExecutor(max_workers=8)


# ── Orchestrator ──────────────────────────────────────────────────────────────

class IDPPipeline:
    """Full IDP hallucination-control pipeline (Ollama edition)."""

    def __init__(self) -> None:
        self._ocr = OCREngine()
        # Three extractors at different temperatures for cross-model diversity
        self._primary_extractor = LLMExtractor(temperature=0.0)
        self._secondary_extractor = LLMExtractor(temperature=0.3)
        self._tertiary_extractor = LLMExtractor(temperature=0.1)
        self._cross_model = CrossModelVerifier()
        self._ocr_agreement = OCRLLMAgreementScorer()
        self._token_confidence = TokenConfidenceScorer()
        self._fusion = ScoreFusionEngine()
        self._router = ConfidenceRouter()
        self._audit = get_audit_logger()

    # ------------------------------------------------------------------
    # Public async entrypoint
    # ------------------------------------------------------------------

    async def process(self, doc_input: DocumentInput) -> DocumentResult:
        """Run the full pipeline for one document.

        Steps:
        1. OCR
        2. 3 parallel LLM extractions (different temperatures)
        3. Per-field: 3 scoring methods (concurrently via threads)
        4. Score fusion
        5. Routing
        6. Audit logging
        7. Return DocumentResult
        """
        loop = asyncio.get_event_loop()

        # ── Step 0: Meta ─────────────────────────────────────────────────
        self._audit.log(doc_input.doc_id, "meta", {
            "filename": os.path.basename(doc_input.file_path),
            "timestamp": time.time(),
            "doc_type": doc_input.document_type,
        })

        # ── Step 1: OCR ──────────────────────────────────────────────────
        ocr_result: OCRResult = await loop.run_in_executor(
            _executor, self._ocr.run, doc_input.file_path
        )
        self._audit.log(doc_input.doc_id, "ocr", {
            "engine": ocr_result.engine,
            "word_count": len(ocr_result.word_level),
            "text_length": len(ocr_result.raw_text),
        })

        # ── Step 2: 3 × LLM extraction (run concurrently) ────────────────
        primary_result, secondary_result, tertiary_result = await asyncio.gather(
            loop.run_in_executor(
                _executor,
                self._extract_with,
                self._primary_extractor,
                ocr_result.raw_text,
                doc_input.fields_to_extract,
                doc_input.document_type,
                doc_input.doc_id,
            ),
            loop.run_in_executor(
                _executor,
                self._extract_with,
                self._secondary_extractor,
                ocr_result.raw_text,
                doc_input.fields_to_extract,
                doc_input.document_type,
                doc_input.doc_id,
            ),
            loop.run_in_executor(
                _executor,
                self._extract_with,
                self._tertiary_extractor,
                ocr_result.raw_text,
                doc_input.fields_to_extract,
                doc_input.document_type,
                doc_input.doc_id,
            ),
        )

        for stage, result in [
            ("llm_primary", primary_result),
            ("llm_secondary", secondary_result),
            ("llm_tertiary", tertiary_result),
        ]:
            self._audit.log(doc_input.doc_id, stage, {
                "model_id": result.model_id,
                "extracted_fields": result.extracted_fields,
            })

        extractions = [primary_result, secondary_result, tertiary_result]

        # ── Step 3 & 4: Score ALL fields in parallel ──────────────────────
        # Each field runs its 3 scoring methods concurrently; all fields
        # are launched simultaneously via asyncio.gather so N fields × 3
        # scorers all run at the same time instead of sequentially.

        async def _score_one_field(field_name: str) -> FieldScore:
            field_value = primary_result.extracted_fields.get(field_name, "")

            (cm_score, cm_flags), (ocr_score, ocr_flags), (tc_score, tc_flags) = (
                await asyncio.gather(
                    loop.run_in_executor(
                        _executor,
                        self._score_cross_model,
                        extractions,
                        field_name,
                    ),
                    loop.run_in_executor(
                        _executor,
                        self._score_ocr_agreement,
                        field_value,
                        ocr_result,
                        field_name,
                    ),
                    loop.run_in_executor(
                        _executor,
                        self._score_token_confidence,
                        primary_result,
                        field_name,
                        field_value,
                    ),
                )
            )

            composite = self._fusion.fuse(
                cross_model_score=cm_score,
                ocr_agreement_score=ocr_score,
                token_confidence_score=tc_score,
                weights=(
                    config.WEIGHT_CROSS_MODEL,
                    config.WEIGHT_OCR_AGREEMENT,
                    config.WEIGHT_TOKEN_CONFIDENCE,
                ),
            )

            decision = self._router.route_field(composite)
            all_flags = cm_flags + ocr_flags + tc_flags

            self._audit.log(doc_input.doc_id, "cross_model_scoring", {
                "field": field_name, "score": cm_score, "flags": cm_flags,
            })
            self._audit.log(doc_input.doc_id, "ocr_agreement_scoring", {
                "field": field_name, "score": ocr_score, "flags": ocr_flags,
            })
            self._audit.log(doc_input.doc_id, "token_confidence_scoring", {
                "field": field_name, "score": tc_score, "flags": tc_flags,
            })
            self._audit.log(doc_input.doc_id, "score_fusion", {
                "field": field_name, "composite_score": composite,
                "routing_decision": decision,
            })

            return FieldScore(
                field_name=field_name,
                value=field_value,
                cross_model_score=cm_score,
                ocr_agreement_score=ocr_score,
                token_confidence_score=tc_score,
                composite_score=composite,
                routing_decision=decision,
                flags=all_flags,
            )

        field_scores: list[FieldScore] = list(
            await asyncio.gather(*[
                _score_one_field(f) for f in doc_input.fields_to_extract
            ])
        )

        # ── Step 5: Document-level routing ───────────────────────────────
        doc_confidence = self._fusion.fuse_document(field_scores)
        overall_decision = self._router.route_document(field_scores)

        self._audit.log(doc_input.doc_id, "routing", {
            "document_confidence": doc_confidence,
            "overall_decision": overall_decision,
        })

        audit_trail = self._audit.build_lineage(doc_input.doc_id)

        return DocumentResult(
            doc_id=doc_input.doc_id,
            document_type=doc_input.document_type,
            field_scores=field_scores,
            document_confidence=doc_confidence,
            overall_decision=overall_decision,
            audit_trail=audit_trail,
        )

    # ------------------------------------------------------------------
    # Private synchronous wrappers (called inside thread pool)
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_with(
        extractor: LLMExtractor,
        ocr_text: str,
        fields: list[str],
        doc_type: str,
        doc_id: str,
    ) -> LLMExtractionResult:
        return extractor.extract(ocr_text, fields, doc_type, doc_id)

    def _score_cross_model(
        self,
        extractions: list[LLMExtractionResult],
        field_name: str,
    ) -> tuple[float, list[str]]:
        return self._cross_model.score(extractions, field_name)

    def _score_ocr_agreement(
        self,
        llm_value: str,
        ocr_result: OCRResult,
        field_name: str,
    ) -> tuple[float, list[str]]:
        return self._ocr_agreement.score(llm_value, ocr_result, field_name)

    def _score_token_confidence(
        self,
        llm_result: LLMExtractionResult,
        field_name: str,
        field_value: str,
    ) -> tuple[float, list[str]]:
        return self._token_confidence.score(llm_result, field_name, field_value)
