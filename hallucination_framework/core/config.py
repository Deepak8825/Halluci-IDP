from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.1")
    OLLAMA_TIMEOUT: int = int(os.getenv("OLLAMA_TIMEOUT", "120"))

    WEIGHT_CROSS_MODEL: float = float(os.getenv("WEIGHT_CROSS_MODEL", "0.35"))
    WEIGHT_OCR_AGREEMENT: float = float(os.getenv("WEIGHT_OCR_AGREEMENT", "0.40"))
    WEIGHT_TOKEN_CONFIDENCE: float = float(os.getenv("WEIGHT_TOKEN_CONFIDENCE", "0.25"))

    THRESHOLD_AUTO_APPROVE: float = float(os.getenv("THRESHOLD_AUTO_APPROVE", "0.85"))
    THRESHOLD_HUMAN_REVIEW: float = float(os.getenv("THRESHOLD_HUMAN_REVIEW", "0.60"))
    MIN_LEVENSHTEIN_RATIO: float = float(os.getenv("MIN_LEVENSHTEIN_RATIO", "0.75"))

    # Document type profiles — weights tuned per document category
    DOCUMENT_TYPE_PROFILES: dict = {
        "invoice": {
            "weights": (0.25, 0.55, 0.20),
            "numeric_strictness": "high",
            "critical_fields": ["total_due", "invoice_number", "tax_amount"],
        },
        "medical": {
            "weights": (0.50, 0.30, 0.20),
            "numeric_strictness": "medium",
            "critical_fields": ["primary_diagnosis", "patient_id", "discharge_condition"],
        },
        "legal": {
            "weights": (0.40, 0.40, 0.20),
            "numeric_strictness": "high",
            "critical_fields": ["contract_value", "expiry_date", "jurisdiction"],
        },
        "generic": {
            "weights": (0.35, 0.40, 0.25),
            "numeric_strictness": "medium",
            "critical_fields": [],
        },
    }


settings = Settings()

# ---------------------------------------------------------------------------
# Module-level aliases so existing imports like `import core.config as config`
# and `config.WEIGHT_CROSS_MODEL` still resolve without change.
# ---------------------------------------------------------------------------
OLLAMA_BASE_URL = settings.OLLAMA_BASE_URL
OLLAMA_MODEL = settings.OLLAMA_MODEL
OLLAMA_TIMEOUT = settings.OLLAMA_TIMEOUT

WEIGHT_CROSS_MODEL = settings.WEIGHT_CROSS_MODEL
WEIGHT_OCR_AGREEMENT = settings.WEIGHT_OCR_AGREEMENT
WEIGHT_TOKEN_CONFIDENCE = settings.WEIGHT_TOKEN_CONFIDENCE

THRESHOLD_AUTO_APPROVE = settings.THRESHOLD_AUTO_APPROVE
THRESHOLD_HUMAN_REVIEW = settings.THRESHOLD_HUMAN_REVIEW
MIN_LEVENSHTEIN_RATIO = settings.MIN_LEVENSHTEIN_RATIO
