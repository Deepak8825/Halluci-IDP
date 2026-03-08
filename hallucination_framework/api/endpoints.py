from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import time
import uuid
from typing import List

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.models import DocumentInput, DocumentResult
from core.exceptions import AuditLogNotFoundError
from core.config import settings
from audit.logger import get_audit_logger

router = APIRouter()


# ------------------------------------------------------------------
# Deferred import to avoid circular dependency during app startup
# ------------------------------------------------------------------

def _get_pipeline():  # type: ignore
    from main import IDPPipeline  # noqa: PLC0415
    return IDPPipeline()


# ------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------

@router.get("/health")
def health() -> dict:
    """Health-check endpoint — reports Ollama server status."""
    from llm.ollama_client import OllamaClient
    client = OllamaClient()
    ollama_up = client.is_running()
    available_models = client.list_models() if ollama_up else []

    return {
        "status": "ok" if ollama_up else "degraded",
        "ollama_running": ollama_up,
        "ollama_url": settings.OLLAMA_BASE_URL,
        "active_model": settings.OLLAMA_MODEL,
        "available_models": available_models,
        "version": "2.0.0",
    }


@router.post("/extract", response_model=DocumentResult)
async def extract(doc_input: DocumentInput) -> DocumentResult:
    """Run the full IDP pipeline on a single document.

    Accepts a DocumentInput JSON body and returns a DocumentResult with
    per-field confidence scores and a routing decision.
    """
    pipeline = _get_pipeline()
    try:
        result = await pipeline.process(doc_input)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result


@router.post("/extract/batch", response_model=list[DocumentResult])
async def extract_batch(docs: list[DocumentInput]) -> list[DocumentResult]:
    """Run the full IDP pipeline on a batch of documents in parallel.

    Returns a list of DocumentResult objects in the same order as the input.
    """
    pipeline = _get_pipeline()
    try:
        results = await asyncio.gather(*[pipeline.process(doc) for doc in docs])
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return list(results)


@router.get("/audit/list")
def list_audits() -> list:
    """Return a summary of all processed documents stored in the audit log."""
    logger = get_audit_logger()
    return logger.list_all()


@router.get("/audit/{doc_id}")
def get_audit(doc_id: str) -> dict:
    """Return the stored audit trail for a processed document."""
    logger = get_audit_logger()
    try:
        return logger.build_lineage(doc_id)
    except AuditLogNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# In-memory job progress store for SSE
# ------------------------------------------------------------------

job_progress: dict[str, list] = {}


def push_progress(job_id: str, file_name: str, stage: str, pct: int, status: str) -> None:
    """Append a progress event for the given job_id."""
    if not job_id:
        return
    if job_id not in job_progress:
        job_progress[job_id] = []
    job_progress[job_id].append({
        "file": file_name,
        "stage": stage,
        "pct": pct,
        "status": status,
        "ts": time.time(),
    })


# ------------------------------------------------------------------
# Upload endpoints
# ------------------------------------------------------------------

@router.post("/upload/extract", response_model=list[DocumentResult])
async def upload_and_extract(
    files: List[UploadFile] = File(...),
    document_types: str = Form(...),
    fields_list: str = Form(...),
    doc_ids: str = Form(...),
    job_id: str = Form(default=""),
) -> list[DocumentResult]:
    """Accept multiple uploaded PDF/image files and run the full IDP pipeline on each.

    Form fields:
    - files: one or more uploaded files
    - document_types: comma-separated doc types matching each file
    - fields_list: JSON string — array of string arrays, one per file
    - doc_ids: comma-separated document IDs, one per file
    - job_id: optional job identifier for SSE progress streaming
    """
    doc_types_list = [t.strip() for t in document_types.split(",")]
    fields_parsed: list[list[str]] = json.loads(fields_list)
    doc_ids_list = [d.strip() for d in doc_ids.split(",")]

    results: list[DocumentResult] = []
    temp_dir = tempfile.mkdtemp()

    try:
        for i, upload in enumerate(files):
            fname = upload.filename or f"file_{i+1}"
            temp_path = os.path.join(temp_dir, fname)

            # Save uploaded bytes to temp file
            content = await upload.read()
            with open(temp_path, "wb") as fh:
                fh.write(content)

            push_progress(job_id, fname, "OCR", 10, "processing")

            doc_input = DocumentInput(
                doc_id=doc_ids_list[i] if i < len(doc_ids_list) else f"doc-{i + 1}",
                file_path=temp_path,
                document_type=doc_types_list[i] if i < len(doc_types_list) else "generic",
                fields_to_extract=fields_parsed[i] if i < len(fields_parsed) else [],
            )

            push_progress(job_id, fname, "LLM Extraction", 30, "processing")

            pipeline = _get_pipeline()
            try:
                push_progress(job_id, fname, "LLM Pass 1/3", 40, "processing")
                result = await pipeline.process(doc_input)
                push_progress(job_id, fname, "Score Fusion", 90, "processing")
            except Exception as exc:
                push_progress(job_id, fname, "Error", 0, "error")
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to process {fname}: {exc}",
                ) from exc

            push_progress(job_id, fname, "Complete", 100, "complete")
            results.append(result)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    return results


@router.get("/upload/progress/{job_id}")
async def stream_progress(job_id: str) -> StreamingResponse:
    """Server-Sent Events endpoint for live per-file progress.

    Each event payload: {"file": "...", "stage": "...", "pct": 0-100, "status": "processing|complete|error"}
    """

    async def event_generator():
        last_index = 0
        elapsed = 0.0
        while elapsed < 120:
            events = job_progress.get(job_id, [])
            if len(events) > last_index:
                for event in events[last_index:]:
                    yield f"data: {json.dumps(event)}\n\n"
                last_index = len(events)
                if any(e.get("status") == "complete" for e in events):
                    break
            await asyncio.sleep(0.5)
            elapsed += 0.5

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ------------------------------------------------------------------
# Streaming extract endpoint — processes all docs in parallel, SSE
# ------------------------------------------------------------------

@router.post("/extract/stream")
async def extract_stream(
    files: List[UploadFile] = File(...),
    document_types: str = Form(...),
    fields_list: str = Form(...),
    doc_ids: str = Form(...),
) -> StreamingResponse:
    """Accept multiple file uploads and stream each completed DocumentResult
    back to the client as an SSE event the moment it finishes, without
    waiting for all documents to complete.

    SSE event types:
      event: progress  — stage update for a document
      event: result    — full DocumentResult when a doc completes
      event: error     — if a single doc fails (others continue)
      event: done      — all documents finished
    """
    doc_types_list = [t.strip() for t in document_types.split(",")]
    fields_parsed: list[list[str]] = json.loads(fields_list)
    doc_ids_list = [d.strip() for d in doc_ids.split(",")]
    temp_dir = tempfile.mkdtemp()

    # Save all uploaded files to temp dir up-front (before streaming starts)
    saved_files: list[dict] = []
    for i, upload in enumerate(files):
        ext = os.path.splitext(upload.filename or ".bin")[1]
        temp_path = os.path.join(temp_dir, f"{uuid.uuid4().hex}{ext}")
        content = await upload.read()
        with open(temp_path, "wb") as fh:
            fh.write(content)
        saved_files.append({
            "path":     temp_path,
            "name":     upload.filename or f"file-{i + 1}",
            "doc_id":   doc_ids_list[i] if i < len(doc_ids_list) else f"doc-{i + 1}",
            "doc_type": doc_types_list[i] if i < len(doc_types_list) else "generic",
            "fields":   fields_parsed[i] if i < len(fields_parsed) else [],
        })

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()

        async def process_one(file_info: dict) -> None:
            """Process a single document and push events onto the shared queue."""
            try:
                await queue.put(("progress", {
                    "doc_id": file_info["doc_id"],
                    "file":   file_info["name"],
                    "stage":  "OCR Extraction",
                    "pct":    10,
                }))

                doc_input = DocumentInput(
                    doc_id=file_info["doc_id"],
                    file_path=file_info["path"],
                    document_type=file_info["doc_type"],
                    fields_to_extract=file_info["fields"],
                )

                await queue.put(("progress", {
                    "doc_id": file_info["doc_id"],
                    "file":   file_info["name"],
                    "stage":  "LLM Extraction",
                    "pct":    35,
                }))

                pipeline = _get_pipeline()
                result = await pipeline.process(doc_input)

                await queue.put(("progress", {
                    "doc_id": file_info["doc_id"],
                    "file":   file_info["name"],
                    "stage":  "Hallucination Scoring",
                    "pct":    80,
                }))

                await queue.put(("result", {
                    "doc_id": file_info["doc_id"],
                    "file":   file_info["name"],
                    "pct":    100,
                    "result": result.model_dump(),
                }))

            except Exception as exc:  # noqa: BLE001
                await queue.put(("error", {
                    "doc_id": file_info["doc_id"],
                    "file":   file_info["name"],
                    "error":  str(exc),
                }))

        # Launch all documents in parallel
        tasks = [asyncio.create_task(process_one(f)) for f in saved_files]

        completed = 0
        total = len(saved_files)

        while completed < total:
            try:
                event_type, data = await asyncio.wait_for(
                    queue.get(), timeout=180.0
                )
                yield f"event: {event_type}\ndata: {json.dumps(data)}\n\n"
                if event_type in ("result", "error"):
                    completed += 1
            except asyncio.TimeoutError:
                yield f"event: error\ndata: {json.dumps({'error': 'timeout waiting for results'})}\n\n"
                break

        await asyncio.gather(*tasks, return_exceptions=True)
        shutil.rmtree(temp_dir, ignore_errors=True)
        yield f"event: done\ndata: {json.dumps({'total': total, 'completed': completed})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":     "no-cache",
            "X-Accel-Buffering": "no",
            "Connection":        "keep-alive",
        },
    )


# ------------------------------------------------------------------
# Weight Evaluation endpoints
# ------------------------------------------------------------------

class _ApplyWeightsRequest(BaseModel):
    cross_model:      float
    ocr_agreement:    float
    token_confidence: float


@router.get("/evaluate/weights")
def evaluate_weights() -> dict:
    """Run the offline weight evaluation (no Ollama needed).

    Returns full metrics: separation power, catch rate, false-positive rate,
    and data-driven suggested weights for each detection method.
    """
    try:
        import sys
        _scripts_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts")
        if _scripts_dir not in sys.path:
            sys.path.insert(0, _scripts_dir)
        from evaluate_weights import run_evaluation  # noqa: PLC0415
        return run_evaluation()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/evaluate/apply-weights")
def apply_weights(req: _ApplyWeightsRequest) -> dict:
    """Apply new weights to the running configuration (in-memory).

    Validates that the three weights sum to 1.0 (±0.01 tolerance), then
    updates the module-level aliases used by the IDP pipeline at call time.
    """
    total = req.cross_model + req.ocr_agreement + req.token_confidence
    if abs(total - 1.0) > 0.01:
        raise HTTPException(
            status_code=422,
            detail=f"Weights must sum to 1.0, got {total:.4f}",
        )

    import core.config as _cfg  # noqa: PLC0415
    _cfg.settings.WEIGHT_CROSS_MODEL      = req.cross_model
    _cfg.settings.WEIGHT_OCR_AGREEMENT    = req.ocr_agreement
    _cfg.settings.WEIGHT_TOKEN_CONFIDENCE = req.token_confidence
    _cfg.WEIGHT_CROSS_MODEL               = req.cross_model
    _cfg.WEIGHT_OCR_AGREEMENT             = req.ocr_agreement
    _cfg.WEIGHT_TOKEN_CONFIDENCE          = req.token_confidence

    return {
        "status": "applied",
        "new_weights": {
            "cross_model":      req.cross_model,
            "ocr_agreement":    req.ocr_agreement,
            "token_confidence": req.token_confidence,
        },
    }
