# Run Guide — IDP Hallucination Framework v2.0

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Installation](#2-installation)
3. [Ollama Setup](#3-ollama-setup)
4. [Environment Configuration](#4-environment-configuration)
5. [Running the Server](#5-running-the-server)
6. [Using the Frontend](#6-using-the-frontend)
7. [API Usage](#7-api-usage)
8. [Running Tests](#8-running-tests)
9. [Live End-to-End Test](#9-live-end-to-end-test)
10. [Changing Models](#10-changing-models)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | 3.10+ | 3.12 recommended |
| pip | latest | `pip install --upgrade pip` |
| Tesseract OCR | 5.x | System package — see below |
| Ollama | latest | Local LLM server — see section 3 |

### Install Tesseract

**Windows**
Download and run the installer from https://github.com/UB-Mannheim/tesseract/wiki
Default install path: `C:\Program Files\Tesseract-OCR\`
Add it to your system `PATH`, or set in code via:
```python
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
```

**macOS**
```bash
brew install tesseract
```

**Ubuntu / Debian**
```bash
sudo apt install tesseract-ocr
```

---

## 2. Installation

```bash
# 1. Clone / navigate to the project
cd hallucination_framework

# 2. (Recommended) Create a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 3. Install all Python dependencies
pip install -r requirements.txt
```

**Key packages installed:**

| Package | Purpose |
|---------|---------|
| `fastapi` | Web framework |
| `uvicorn` | ASGI server |
| `pydantic` | Data validation |
| `pytesseract` | OCR wrapper |
| `Pillow` | Image processing |
| `numpy` / `scipy` | Numeric processing |
| `requests` | HTTP client (Ollama) |
| `aiofiles` | Async static file serving |
| `python-dotenv` | Environment config |
| `httpx` / `pytest` | Testing |

---

## 3. Ollama Setup

Ollama is the local LLM server that powers the three extraction passes.

### Install Ollama

| Platform | Instructions |
|----------|-------------|
| **Windows** | Download installer at https://ollama.com/download |
| **macOS** | `brew install ollama` |
| **Linux** | `curl -fsSL https://ollama.com/install.sh \| sh` |

### Pull the default model (~4 GB, one-time download)

```bash
ollama pull llama3.1
```

### Start the Ollama server

```bash
ollama serve
```

Ollama runs at `http://localhost:11434`. Leave this terminal open.

### Verify Ollama is working

```bash
curl http://localhost:11434/api/tags
```

Expected: a JSON object listing available models.

---

## 4. Environment Configuration

```bash
# Copy the example config
cp .env.example .env
```

Edit `.env` to override any defaults:

```dotenv
# Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.1
OLLAMA_TIMEOUT=120

# Score fusion weights (must sum to 1.0)
WEIGHT_CROSS_MODEL=0.35
WEIGHT_OCR_AGREEMENT=0.40
WEIGHT_TOKEN_CONFIDENCE=0.25

# Routing thresholds
THRESHOLD_AUTO_APPROVE=0.85
THRESHOLD_HUMAN_REVIEW=0.60
MIN_LEVENSHTEIN_RATIO=0.75
```

> All values shown are the defaults. The `.env` file is optional if you are happy with the defaults.

---

## 5. Running the Server

```bash
# From the hallucination_framework directory:

# Development (hot-reload on file changes)
uvicorn main:app --reload

# Production (fixed workers)
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Expected startup output:**
```
INFO:     Will watch for changes in these directories: [...]
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started reloader process [...] using WatchFiles
INFO:     Started server process [...]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

### Verify the server is running

```bash
curl http://localhost:8000/health
```

With Ollama running, expected response:
```json
{
  "status": "ok",
  "ollama_running": true,
  "ollama_url": "http://localhost:11434",
  "active_model": "llama3.1",
  "available_models": ["llama3.1"],
  "version": "2.0.0"
}
```

Without Ollama:
```json
{
  "status": "degraded",
  "ollama_running": false,
  ...
}
```

---

## 6. Using the Frontend

Open your browser at:

```
http://localhost:8000
```

### Dashboard tab
- Shows live Ollama connectivity status and active model.
- Displays routing thresholds and score fusion weights.
- Click **Refresh Status** to re-poll `/health`.

### Extract Document tab
- Fill in the form fields:
  - **Document ID** — any unique string (e.g. `invoice-001`)
  - **Document Type** — `invoice` / `medical` / `legal` / `generic`
  - **File Path** — absolute path to the document image or PDF on the server machine
  - **Fields to Extract** — comma-separated field names (e.g. `invoice_number, total_due, vendor_name`)
- Click **Load Example** to pre-populate an invoice example.
- Click **Run Extraction** to process the document.
- Results show:
  - Document confidence meter (color-coded)
  - Overall routing decision badge
  - Per-field table with individual scores and flags
  - Full audit trail JSON

### Batch Extract tab
- Paste a JSON array of `DocumentInput` objects.
- Click **Load Example** to pre-populate two sample documents.
- Results show a summary card (totals by decision) plus a per-document table.

### Audit Trail tab
- Enter a `doc_id` that was previously processed.
- Click **Fetch Audit** to view the full ordered pipeline lineage for that document.

---

## 7. API Usage

Interactive API documentation is available at:

- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

### POST /extract — single document

```bash
curl -X POST http://localhost:8000/extract \
  -H "Content-Type: application/json" \
  -d '{
    "doc_id": "doc-001",
    "file_path": "/absolute/path/to/document.pdf",
    "document_type": "invoice",
    "fields_to_extract": ["invoice_number", "vendor_name", "total_due", "tax_amount"]
  }'
```

**Response shape:**
```json
{
  "doc_id": "doc-001",
  "document_type": "invoice",
  "field_scores": [
    {
      "field_name": "invoice_number",
      "value": "INV-2024-001",
      "cross_model_score": 0.96,
      "ocr_agreement_score": 0.93,
      "token_confidence_score": 0.89,
      "composite_score": 0.93,
      "routing_decision": "AUTO_APPROVE",
      "flags": []
    }
  ],
  "document_confidence": 0.91,
  "overall_decision": "AUTO_APPROVE",
  "audit_trail": { ... }
}
```

---

### POST /extract/batch — multiple documents

```bash
curl -X POST http://localhost:8000/extract/batch \
  -H "Content-Type: application/json" \
  -d '[
    {
      "doc_id": "doc-001",
      "file_path": "/data/inv001.pdf",
      "document_type": "invoice",
      "fields_to_extract": ["invoice_number", "total_due"]
    },
    {
      "doc_id": "doc-002",
      "file_path": "/data/med001.pdf",
      "document_type": "medical",
      "fields_to_extract": ["patient_id", "primary_diagnosis"]
    }
  ]'
```

Returns a JSON array of `DocumentResult` objects in the same order.

---

### GET /audit/{doc_id} — audit trail

```bash
curl http://localhost:8000/audit/doc-001
```

**Response shape:**
```json
{
  "doc_id": "doc-001",
  "created_at": "2026-03-08T12:34:56",
  "pipeline": [
    { "stage": "ocr",     "data": { "engine": "tesseract", "word_count": 312 } },
    { "stage": "llm_primary",    "data": { "model_id": "llama3.1", "extracted_fields": { ... } } },
    { "stage": "llm_secondary",  "data": { ... } },
    { "stage": "llm_tertiary",   "data": { ... } },
    { "stage": "cross_model_scoring",     "data": { ... } },
    { "stage": "ocr_agreement_scoring",   "data": { ... } },
    { "stage": "token_confidence_scoring","data": { ... } },
    { "stage": "score_fusion",   "data": { ... } },
    { "stage": "routing",        "data": { ... } }
  ]
}
```

---

## 8. Running Tests

All tests use mocks — **Ollama does not need to be running**.

```bash
# Run all tests with verbose output
pytest tests/ -v

# Run a specific test file
pytest tests/test_api.py -v
pytest tests/test_fusion.py -v
pytest tests/test_agreement.py -v
pytest tests/test_ocr.py -v
pytest tests/test_ollama_client.py -v

# Run with coverage (requires pytest-cov)
pip install pytest-cov
pytest tests/ -v --cov=. --cov-report=term-missing
```

**Expected output (no failures):**
```
tests/test_api.py::TestHealthEndpoint::test_health_200 PASSED
tests/test_api.py::TestHealthEndpoint::test_health_status_ok PASSED
...
tests/test_fusion.py::TestScoreFusionEngineFuse::test_perfect_scores PASSED
...
======= X passed in Y.XXs =======
```

---

## 9. Live End-to-End Test

This script tests the actual Ollama integration with a sample invoice fixture.

**Requires Ollama to be running with `llama3.1` pulled.**

```bash
# Terminal 1
ollama serve

# Terminal 2
python scripts/test_live.py
```

**Expected output (abbreviated):**
```
Ollama is running. Available models: ['llama3.1']
Using model: llama3.1

--- LLM Extraction Results ---
invoice_number  : PASS  (extracted: INV-2024-001, expected: INV-2024-001)
vendor_name     : PASS  (extracted: Acme Corp, expected: Acme Corp)
total_due       : PASS  (extracted: $1500.00, expected: $1500.00)

--- OCR Agreement Scores ---
invoice_number  : 0.92  flags: []
vendor_name     : 0.88  flags: []
total_due       : 0.91  flags: []
```

---

## 10. Changing Models

To switch from `llama3.1` to a different model, edit `.env`:

```dotenv
OLLAMA_MODEL=mistral
```

Then pull the model if you haven't already, and restart the server:

```bash
ollama pull mistral
uvicorn main:app --reload
```

**Supported models and trade-offs:**

| Model | Size | Speed | Quality | Good For |
|-------|------|-------|---------|----------|
| `llama3.1` | ~4 GB | Medium | High | Default — best overall |
| `mistral` | ~4 GB | Fast | Good | High-volume workloads |
| `phi3` | ~2.3 GB | Very fast | Decent | Low-memory machines |
| `llama3.2` | ~2 GB | Fastest | Basic | Quick prototyping |

---

## 11. Troubleshooting

### `status: degraded` in health check
Ollama is not running. Start it:
```bash
ollama serve
```

### `TesseractNotFoundError`
Tesseract is not installed or not on `PATH`. Verify:
```bash
tesseract --version
```
On Windows, ensure `C:\Program Files\Tesseract-OCR` is in your system `PATH`.

### `ModuleNotFoundError: No module named 'aiofiles'`
```bash
pip install aiofiles>=23.2.0
```

### `Address already in use` on port 8000
A previous server process is still running. Find and stop it:
```bash
# Windows
netstat -ano | findstr :8000
taskkill /PID <pid> /F

# macOS / Linux
lsof -ti:8000 | xargs kill -9
```

### OCR returns empty or garbled text
- Ensure the file path is absolute and the file exists on the server machine.
- Check that the image is not too small (minimum ~1200px recommended; the preprocessor upscales automatically).
- For PDFs, ensure they are not encrypted.

### LLM extraction returns empty fields
- Check Ollama is running: `curl http://localhost:11434/api/tags`
- Verify the model is downloaded: `ollama list`
- Increase `OLLAMA_TIMEOUT` in `.env` if the model is slow to respond.
- Check the Ollama logs in the terminal running `ollama serve`.

### Audit trail returns 404
The document has not been processed in the current server session (audit log is in-memory and resets on restart), or the `doc_id` does not match exactly what was submitted.

### `ScoreFusionError: weights do not sum to 1.0`
The three `WEIGHT_*` values in `.env` must sum to exactly `1.0` (±0.01 tolerance). Verify:
```
WEIGHT_CROSS_MODEL + WEIGHT_OCR_AGREEMENT + WEIGHT_TOKEN_CONFIDENCE = 1.0
```

---

## Quick Reference

```bash
# Full startup sequence (3 terminals)

# Terminal 1 — Ollama
ollama serve

# Terminal 2 — Framework
cd hallucination_framework
source .venv/bin/activate     # or .venv\Scripts\activate on Windows
uvicorn main:app --reload

# Terminal 3 — Tests (optional)
cd hallucination_framework
pytest tests/ -v

# Browser
open http://localhost:8000
```
