# Project Status — IDP Hallucination Framework v2.0

## Summary

A production-ready **Intelligent Document Processing (IDP) Hallucination Control Framework** that OCRs scanned documents, extracts structured fields using a local LLM (Ollama), and detects hallucinations using three independent scoring methods. Fully operational end-to-end with a browser-based frontend.

---

## Implementation Phases

| # | Phase | Status | Description |
|---|-------|--------|-------------|
| 1 | Core Foundation | Complete | Pydantic models, config, exceptions |
| 2 | OCR Pipeline | Complete | Tesseract + image preprocessing |
| 3 | LLM Extraction | Complete | Ollama client, structured prompts, JSON parsing |
| 4 | Hallucination Scoring | Complete | Three independent scoring methods |
| 5 | Score Fusion & Routing | Complete | Weighted fusion with sigmoid calibration |
| 6 | REST API | Complete | FastAPI endpoints + audit trail |
| 7 | Test Suite | Complete | Unit + integration tests, no Ollama required |
| 8 | Frontend (Phase 4) | Complete | 4-tab browser UI served from FastAPI |

---

## Module Completion

### `core/` — Foundation
| File | Status | Notes |
|------|--------|-------|
| `config.py` | Complete | Env-driven settings with per-doc-type weight profiles |
| `models.py` | Complete | 5 Pydantic models with strict `extra="forbid"` |
| `exceptions.py` | Complete | Full hierarchy: framework + Ollama-specific |

### `ocr/` — Image Processing & OCR
| File | Status | Notes |
|------|--------|-------|
| `preprocessor.py` | Complete | Grayscale → DPI normalise → sharpen → Otsu binarize |
| `engine.py` | Complete | Tesseract integration, word-level confidence extraction |

### `llm/` — Language Model Extraction
| File | Status | Notes |
|------|--------|-------|
| `ollama_client.py` | Complete | HTTP wrapper for `/api/generate` + `/api/chat`; health + model listing |
| `extractor.py` | Complete | JSON response parsing with markdown fence / prose tolerance |
| `prompts.py` | Complete | Doc-type-aware few-shot prompt builder with 4 example profiles |

### `hallucination/` — Scoring Methods
| File | Status | Notes |
|------|--------|-------|
| `cross_model.py` | Complete | Pairwise Levenshtein similarity across 3 LLM extractions (Method 1) |
| `ocr_llm_agreement.py` | Complete | Verbatim / Jaccard grounding + numeric strict-match + OCR confidence penalty (Method 2) |
| `token_confidence.py` | Complete | Consistency sampling at 3 temperatures (Method 3) |
| `score_fusion.py` | Complete | Weighted linear combination + Platt sigmoid calibration + harmonic document mean |

### `router/` — Decision Routing
| File | Status | Notes |
|------|--------|-------|
| `confidence_router.py` | Complete | Field routing (≥0.85 / ≥0.60 / <0.60) + document-level cascade logic |

### `audit/` — Lineage Tracking
| File | Status | Notes |
|------|--------|-------|
| `logger.py` | Complete | In-memory per-document event log; ordered `build_lineage()` output |

### `api/` — REST API
| File | Status | Notes |
|------|--------|-------|
| `endpoints.py` | Complete | `/health`, `/extract`, `/extract/batch`, `/audit/{doc_id}` |

### `frontend/` — Browser UI (Phase 4)
| File | Status | Notes |
|------|--------|-------|
| `index.html` | Complete | 4-tab SPA: Dashboard, Extract Document, Batch Extract, Audit Trail |
| `style.css` | Complete | Dark theme, responsive layout, confidence bars, decision badges |
| `app.js` | Complete | Vanilla JS; tab navigation, health polling, form submit, result rendering |

### `tests/` — Test Coverage
| File | Status | Notes |
|------|--------|-------|
| `test_api.py` | Complete | FastAPI endpoints via TestClient; all responses mocked |
| `test_agreement.py` | Complete | `OCRLLMAgreementScorer`, `jaccard_similarity`, `is_numeric_field` |
| `test_fusion.py` | Complete | `ScoreFusionEngine.fuse()` and `fuse_document()` edge cases |
| `test_ocr.py` | Complete | `OCREngine.run()`, word-level parsing, confidence map |
| `test_ollama_client.py` | Complete | `OllamaClient`, `LLMExtractor._parse_json_response()` |
| `fixtures/generator.py` | Complete | Invoice, medical, generic sample documents |

---

## Pipeline Architecture

```
Document (file_path)
        │
        ▼
 ┌─────────────┐
 │  OCR Engine │  pytesseract — raw text + word-level confidence
 └──────┬──────┘
        │ raw_text
        ├──────────────────────────────┐
        ▼                              │
 ┌──────────────┐  T=0.0              │
 │ LLM Primary  │──────────┐          │
 └──────────────┘          │          │
 ┌──────────────┐  T=0.3   │          │
 │ LLM Secondary│──────────┤          │
 └──────────────┘          │          │
 ┌──────────────┐  T=0.1   │          │
 │ LLM Tertiary │──────────┘          │
 └──────────────┘          │          │
              [3 extractions]         │
        ┌─────────────────┐           │
        │  Per-field loop │           │
        │  (concurrent)   │           │
        │                 │           │
        │ ┌─────────────┐ │           │
        │ │Cross-Model  │◄├───────────┘ (3 extractions)
        │ │   Scorer    │ │
        │ └──────┬──────┘ │
        │ ┌──────▼──────┐ │
        │ │OCR Agreement│◄├─────────── (llm_value + OCRResult)
        │ │   Scorer    │ │
        │ └──────┬──────┘ │
        │ ┌──────▼──────┐ │
        │ │    Token    │◄├─────────── (LLMExtractionResult)
        │ │ Confidence  │ │
        │ └──────┬──────┘ │
        │        │        │
        │ ┌──────▼──────┐ │
        │ │Score Fusion │  │  weighted avg → Platt sigmoid
        │ └──────┬──────┘ │
        │ ┌──────▼──────┐ │
        │ │   Router    │  │  AUTO_APPROVE / HUMAN_REVIEW / REJECT
        │ └─────────────┘ │
        └─────────────────┘
                 │
        ┌────────▼────────┐
        │  Audit Logger   │  ordered event lineage
        └────────┬────────┘
                 │
        ┌────────▼────────┐
        │ DocumentResult  │  → JSON response
        └─────────────────┘
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Serves frontend `index.html` |
| `GET` | `/health` | Ollama status, active model, available models |
| `POST` | `/extract` | Run full pipeline on one document |
| `POST` | `/extract/batch` | Run pipeline on a list of documents |
| `GET` | `/audit/{doc_id}` | Retrieve pipeline lineage for a document |
| `GET` | `/frontend/*` | Static assets (CSS, JS) |
| `GET` | `/docs` | Auto-generated Swagger UI |
| `GET` | `/redoc` | Auto-generated ReDoc UI |

---

## Routing Decision Logic

```
Field level:
  composite ≥ 0.85  →  AUTO_APPROVE
  composite ≥ 0.60  →  HUMAN_REVIEW
  composite < 0.60  →  REJECT

Document level (cascade):
  any field = REJECT             →  REJECT
  ≥ 30% fields = HUMAN_REVIEW   →  HUMAN_REVIEW
  otherwise                      →  AUTO_APPROVE
```

---

## Score Fusion Weights (defaults)

| Scoring Method | Global Default | Invoice | Medical | Legal |
|----------------|---------------|---------|---------|-------|
| Cross-Model | 35% | 25% | 50% | 40% |
| OCR Agreement | 40% | 55% | 30% | 40% |
| Token Confidence | 25% | 20% | 20% | 20% |

---

## Known Constraints

- **Audit trail is in-memory only** — restarting the server clears all audit logs.
- **Batch extraction is sequential** — documents in `/extract/batch` are processed one by one, not in parallel.
- **Tesseract must be installed system-wide** — it is not a Python package; see Run Guide for installation.
- **Ollama must be running locally** — the framework does not start Ollama automatically; status shows `degraded` without it.
- **`logprobs` field is always `null`** — Ollama's `/api/generate` does not expose token log-probabilities in standard mode; the `TokenConfidenceScorer` approximates confidence via consistency sampling instead.
