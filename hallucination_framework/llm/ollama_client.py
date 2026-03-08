from __future__ import annotations

import os
from typing import Optional

import requests

from core.exceptions import OllamaNotRunningError, OllamaTimeoutError, OllamaAPIError

# Simple in-process response cache for deterministic (temperature=0.0) calls.
# Key: (model, prompt, system). Avoids repeating identical Ollama requests.
_response_cache: dict[tuple, str] = {}


class OllamaClient:
    """Thin wrapper around Ollama's local REST API.

    Replaces anthropic.Anthropic() entirely.
    No API key required — communicates with a locally running Ollama server.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 60,
    ) -> None:
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.model = model or os.getenv("OLLAMA_MODEL", "llama3.1")
        self.timeout = int(os.getenv("OLLAMA_TIMEOUT", timeout))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        system: Optional[str] = None,
    ) -> str:
        """Single-turn completion via POST /api/generate.

        Returns the response text as a plain string.

        Ollama /api/generate payload:
        {
          "model": "llama3.1",
          "prompt": "...",
          "system": "...",          # optional system prompt
          "stream": false,
          "options": {
            "temperature": 0.0,
            "num_predict": 1024,
            "seed": 42              # deterministic when temp=0
          }
        }
        """
        # Return cached result for deterministic calls (temperature=0.0)
        cache_key: tuple | None = None
        if temperature == 0.0:
            cache_key = (self.model, prompt, system or "")
            if cache_key in _response_cache:
                return _response_cache[cache_key]

        payload: dict = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "seed": 42 if temperature == 0.0 else -1,
            },
        }
        if system:
            payload["system"] = system

        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            result = data.get("response", "").strip()
            if cache_key is not None:
                _response_cache[cache_key] = result
            return result

        except requests.exceptions.ConnectionError as exc:
            raise OllamaNotRunningError(
                f"Cannot connect to Ollama at {self.base_url}. "
                "Run 'ollama serve' in a terminal first."
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise OllamaTimeoutError(
                f"Ollama timed out after {self.timeout}s. "
                "Try a smaller model or increase OLLAMA_TIMEOUT in .env"
            ) from exc
        except Exception as exc:
            raise OllamaAPIError(f"Ollama API error: {exc}") from exc

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> str:
        """Multi-turn chat via POST /api/chat.

        messages format: [{"role": "user"|"assistant"|"system", "content": "..."}]
        Returns assistant response text.
        """
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "seed": 42 if temperature == 0.0 else -1,
            },
        }
        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "").strip()

        except requests.exceptions.ConnectionError as exc:
            raise OllamaNotRunningError(
                "Cannot connect to Ollama. Run 'ollama serve' first."
            ) from exc
        except Exception as exc:
            raise OllamaAPIError(f"Ollama chat error: {exc}") from exc

    def is_running(self) -> bool:
        """Health check — returns True if Ollama server is up."""
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return r.status_code == 200
        except Exception:
            return False

    def list_models(self) -> list[str]:
        """Return list of locally available model names."""
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            r.raise_for_status()
            return [m["name"] for m in r.json().get("models", [])]
        except Exception:
            return []
