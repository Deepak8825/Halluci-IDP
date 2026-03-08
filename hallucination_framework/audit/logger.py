from __future__ import annotations

import datetime
from typing import Any

from core.exceptions import AuditLogNotFoundError


class AuditLogger:
    """In-memory audit logger that records the full decision lineage per document."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def log(self, doc_id: str, stage: str, data: dict[str, Any]) -> None:
        """Append a stage entry to the audit trail for doc_id.

        Args:
            doc_id: Unique identifier of the document being processed.
            stage: Pipeline stage name, e.g. "ocr", "llm_extraction",
                   "cross_model_scoring", "score_fusion", "routing".
            data: Arbitrary serialisable dict describing what happened.
        """
        if doc_id not in self._store:
            self._store[doc_id] = {
                "doc_id": doc_id,
                "created_at": _iso_now(),
                "stages": {},
            }
        entry = {
            "timestamp": _iso_now(),
            "data": data,
        }
        # If a stage is logged multiple times (e.g., per-field scores), accumulate
        if stage in self._store[doc_id]["stages"]:
            existing = self._store[doc_id]["stages"][stage]
            if isinstance(existing, list):
                existing.append(entry)
            else:
                self._store[doc_id]["stages"][stage] = [existing, entry]
        else:
            self._store[doc_id]["stages"][stage] = entry

    def get(self, doc_id: str) -> dict[str, Any]:
        """Retrieve the full audit trail for a document.

        Raises:
            AuditLogNotFoundError: If no trail exists for doc_id.
        """
        if doc_id not in self._store:
            raise AuditLogNotFoundError(doc_id)
        return self._store[doc_id]

    def build_lineage(self, doc_id: str) -> dict[str, Any]:
        """Return annotated decision lineage: OCR → per-method scores → fusion → routing.

        Raises:
            AuditLogNotFoundError: If no trail exists for doc_id.
        """
        raw = self.get(doc_id)
        stages = raw.get("stages", {})

        lineage: dict[str, Any] = {
            "doc_id": doc_id,
            "created_at": raw.get("created_at"),
            "pipeline": [],
        }

        ordered_stages = [
            "meta",
            "ocr",
            "llm_primary",
            "llm_secondary",
            "llm_tertiary",
            "cross_model_scoring",
            "ocr_agreement_scoring",
            "token_confidence_scoring",
            "score_fusion",
            "routing",
        ]

        for stage_name in ordered_stages:
            if stage_name in stages:
                stage_data = stages[stage_name]
                if isinstance(stage_data, list):
                    lineage["pipeline"].append({"stage": stage_name, "entries": stage_data})
                else:
                    lineage["pipeline"].append({"stage": stage_name, **stage_data})

        # Include any extra stages not in the predefined order
        for stage_name, stage_data in stages.items():
            if stage_name not in ordered_stages:
                if isinstance(stage_data, list):
                    lineage["pipeline"].append({"stage": stage_name, "entries": stage_data})
                else:
                    lineage["pipeline"].append(
                        {"stage": stage_name, **(stage_data if isinstance(stage_data, dict) else {"data": stage_data})}
                    )

        return lineage

    def list_all(self) -> list[dict]:
        """Return a summary list of all stored doc_ids with filename and timestamp."""
        results = []
        for k, v in self._store.items():
            meta_stage = v.get("stages", {}).get("meta", {})
            meta_data = meta_stage.get("data", {}) if isinstance(meta_stage, dict) else {}
            results.append({
                "doc_id": k,
                "timestamp": meta_data.get("timestamp", v.get("created_at", "")),
                "filename": meta_data.get("filename", k),
            })
        return results


# ------------------------------------------------------------------
# Module-level singleton (shared across FastAPI app lifetime)
# ------------------------------------------------------------------

_audit_logger = AuditLogger()


def get_audit_logger() -> AuditLogger:
    """Return the shared AuditLogger singleton."""
    return _audit_logger


def _iso_now() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"
