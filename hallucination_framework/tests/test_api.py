"""tests/test_api.py — integration tests for the FastAPI endpoints."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from core.models import DocumentInput, DocumentResult, FieldScore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_document_result(doc_id: str = "doc-001") -> DocumentResult:
    field = FieldScore(
        field_name="invoice_number",
        value="INV-123",
        cross_model_score=0.95,
        ocr_agreement_score=0.92,
        token_confidence_score=0.88,
        composite_score=0.92,
        routing_decision="AUTO_APPROVE",
        flags=[],
    )
    return DocumentResult(
        doc_id=doc_id,
        document_type="invoice",
        field_scores=[field],
        document_confidence=0.92,
        overall_decision="AUTO_APPROVE",
        audit_trail={"doc_id": doc_id, "pipeline": []},
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def client():
    """Return a TestClient for the FastAPI app with IDPPipeline.process mocked."""
    with patch("api.endpoints._get_pipeline") as mock_factory:
        pipeline_mock = MagicMock()
        pipeline_mock.process = AsyncMock(return_value=_make_document_result())
        mock_factory.return_value = pipeline_mock

        from main import app
        with TestClient(app) as c:
            yield c


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestHealthEndpoint:
    def test_health_returns_200(self, client: TestClient) -> None:
        with patch("llm.ollama_client.OllamaClient.is_running", return_value=True):
            with patch("llm.ollama_client.OllamaClient.list_models", return_value=["llama3.1"]):
                response = client.get("/health")
        assert response.status_code == 200

    def test_health_returns_ok_status(self, client: TestClient) -> None:
        with patch("llm.ollama_client.OllamaClient.is_running", return_value=True):
            with patch("llm.ollama_client.OllamaClient.list_models", return_value=["llama3.1"]):
                response = client.get("/health")
        data = response.json()
        assert data["status"] == "ok"

    def test_health_includes_model_and_version(self, client: TestClient) -> None:
        with patch("llm.ollama_client.OllamaClient.is_running", return_value=True):
            with patch("llm.ollama_client.OllamaClient.list_models", return_value=["llama3.1"]):
                response = client.get("/health")
        data = response.json()
        assert "active_model" in data
        assert "version" in data

    def test_health_ollama_running(self, client: TestClient) -> None:
        with patch("llm.ollama_client.OllamaClient.is_running", return_value=True):
            with patch("llm.ollama_client.OllamaClient.list_models", return_value=["llama3.1"]):
                r = client.get("/health")
        assert r.json()["ollama_running"] is True
        assert r.json()["active_model"] == "llama3.1"

    def test_health_ollama_not_running(self, client: TestClient) -> None:
        with patch("llm.ollama_client.OllamaClient.is_running", return_value=False):
            r = client.get("/health")
        assert r.json()["status"] == "degraded"
        assert r.json()["ollama_running"] is False


class TestExtractEndpoint:
    def test_extract_returns_200(self, client: TestClient) -> None:
        payload = {
            "doc_id": "doc-001",
            "file_path": "/fake/path/invoice.pdf",
            "document_type": "invoice",
            "fields_to_extract": ["invoice_number", "total_amount"],
        }
        response = client.post("/extract", json=payload)
        assert response.status_code == 200

    def test_extract_returns_document_result_shape(self, client: TestClient) -> None:
        payload = {
            "doc_id": "doc-001",
            "file_path": "/fake/path/invoice.pdf",
            "document_type": "invoice",
            "fields_to_extract": ["invoice_number"],
        }
        response = client.post("/extract", json=payload)
        data = response.json()

        assert "doc_id" in data
        assert "document_type" in data
        assert "field_scores" in data
        assert "document_confidence" in data
        assert "overall_decision" in data
        assert "audit_trail" in data

    def test_extract_field_scores_have_required_keys(self, client: TestClient) -> None:
        payload = {
            "doc_id": "doc-001",
            "file_path": "/fake/path/doc.png",
            "document_type": "generic",
            "fields_to_extract": ["invoice_number"],
        }
        response = client.post("/extract", json=payload)
        data = response.json()

        assert len(data["field_scores"]) > 0
        field = data["field_scores"][0]
        for key in [
            "field_name",
            "value",
            "cross_model_score",
            "ocr_agreement_score",
            "token_confidence_score",
            "composite_score",
            "routing_decision",
            "flags",
        ]:
            assert key in field

    def test_extract_endpoint_mocks_ollama(self, client: TestClient) -> None:
        mock_response = '{"invoice_number": "INV-001", "total_due": "500.00"}'
        payload = {
            "doc_id": "test-001",
            "file_path": "/fake/path/invoice.pdf",
            "document_type": "invoice",
            "fields_to_extract": ["invoice_number", "total_due"],
        }
        with patch("llm.ollama_client.OllamaClient.generate", return_value=mock_response):
            response = client.post("/extract", json=payload)
        assert response.status_code == 200


class TestAuditEndpoint:
    def test_audit_not_found_returns_404(self, client: TestClient) -> None:
        response = client.get("/audit/nonexistent-doc-id")
        assert response.status_code == 404
