from __future__ import annotations


class HallucinationFrameworkError(Exception):
    """Base exception for all framework errors."""
    pass


class OCRFailedError(HallucinationFrameworkError):
    """Raised when OCR processing fails."""
    def __init__(self, file_path: str, reason: str) -> None:
        super().__init__(f"OCR failed for '{file_path}': {reason}")
        self.file_path = file_path
        self.reason = reason


class LLMExtractionError(HallucinationFrameworkError):
    """Raised when LLM extraction fails (API error or parse failure)."""
    def __init__(self, model_id: str, reason: str) -> None:
        super().__init__(f"LLM extraction failed for model '{model_id}': {reason}")
        self.model_id = model_id
        self.reason = reason


class ScoreFusionError(HallucinationFrameworkError):
    """Raised when score fusion encounters invalid inputs."""
    pass


class AuditLogNotFoundError(HallucinationFrameworkError):
    """Raised when an audit log entry is not found for a doc_id."""
    def __init__(self, doc_id: str) -> None:
        super().__init__(f"Audit trail not found for doc_id '{doc_id}'")
        self.doc_id = doc_id


class InvalidDocumentTypeError(HallucinationFrameworkError):
    """Raised when an unsupported document type is specified."""
    def __init__(self, doc_type: str) -> None:
        super().__init__(f"Unsupported document type: '{doc_type}'")
        self.doc_type = doc_type


# ── Ollama-specific exceptions ─────────────────────────────────────────────

class OllamaNotRunningError(Exception):
    """Raised when Ollama server is not reachable."""
    pass


class OllamaTimeoutError(Exception):
    """Raised when Ollama takes too long to respond."""
    pass


class OllamaAPIError(Exception):
    """Generic Ollama API error."""
    pass


class ModelNotFoundError(Exception):
    """Raised when the requested model is not pulled in Ollama."""
    pass
