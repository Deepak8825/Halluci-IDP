"""tests/test_ollama_client.py — unit tests for the OllamaClient and LLMExtractor."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from core.exceptions import OllamaNotRunningError, OllamaAPIError
from llm.ollama_client import OllamaClient


# ---------------------------------------------------------------------------
# OllamaClient tests
# ---------------------------------------------------------------------------

class TestOllamaClientGenerate:
    def test_generate_returns_text(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": '{"name": "John"}'}
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp):
            client = OllamaClient()
            result = client.generate("extract this", temperature=0.0)

        assert result == '{"name": "John"}'

    def test_generate_raises_on_connection_error(self) -> None:
        with patch("requests.post", side_effect=requests.exceptions.ConnectionError):
            client = OllamaClient()
            with pytest.raises(OllamaNotRunningError):
                client.generate("test")

    def test_generate_strips_whitespace_from_response(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": "  hello world  "}
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp):
            client = OllamaClient()
            result = client.generate("prompt")

        assert result == "hello world"


class TestOllamaClientHealth:
    def test_is_running_true(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"models": [{"name": "llama3.1"}]}

        with patch("requests.get", return_value=mock_resp):
            client = OllamaClient()
            assert client.is_running() is True

    def test_is_running_false_when_server_down(self) -> None:
        with patch("requests.get", side_effect=requests.exceptions.ConnectionError):
            client = OllamaClient()
            assert client.is_running() is False

    def test_list_models(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "models": [{"name": "llama3.1"}, {"name": "mistral"}]
        }
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.get", return_value=mock_resp):
            client = OllamaClient()
            models = client.list_models()

        assert "llama3.1" in models
        assert "mistral" in models


# ---------------------------------------------------------------------------
# LLMExtractor JSON parse tests
# ---------------------------------------------------------------------------

class TestLLMExtractorParsing:
    def test_json_parse_strips_markdown_fences(self) -> None:
        from llm.extractor import LLMExtractor
        extractor = LLMExtractor()
        raw = '```json\n{"invoice_number": "INV-001"}\n```'
        parsed = extractor._parse_json_response(raw, ["invoice_number"])
        assert parsed["invoice_number"] == "INV-001"

    def test_json_parse_handles_no_json(self) -> None:
        from llm.extractor import LLMExtractor
        extractor = LLMExtractor()
        parsed = extractor._parse_json_response("Sorry I cannot help.", ["total"])
        assert parsed["total"] == ""

    def test_json_parse_fills_missing_fields_with_empty_string(self) -> None:
        from llm.extractor import LLMExtractor
        extractor = LLMExtractor()
        raw = '{"invoice_number": "INV-999"}'
        parsed = extractor._parse_json_response(raw, ["invoice_number", "total_due"])
        assert parsed["invoice_number"] == "INV-999"
        assert parsed["total_due"] == ""

    def test_json_parse_handles_json_inside_prose(self) -> None:
        from llm.extractor import LLMExtractor
        extractor = LLMExtractor()
        raw = 'Sure! Here is the JSON: {"vendor": "Acme"} Hope that helps.'
        parsed = extractor._parse_json_response(raw, ["vendor"])
        assert parsed["vendor"] == "Acme"
