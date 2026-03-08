# Ollama Setup (One Time)

1. Install Ollama:
   https://ollama.com/download
   (Mac: `brew install ollama`)
   (Linux: `curl -fsSL https://ollama.com/install.sh | sh`)
   (Windows: download the installer from the site above)

2. Pull the model (do this once, ~4 GB download):
   ```
   ollama pull llama3.1
   ```

3. Start Ollama server:
   ```
   ollama serve
   ```
   Runs at http://localhost:11434

4. Verify it works:
   ```
   curl http://localhost:11434/api/tags
   ```

5. Copy environment config:
   ```
   cp .env.example .env
   ```

6. Run the framework:
   ```
   uvicorn main:app --reload
   ```

7. Check health:
   ```
   curl http://localhost:8000/health
   ```
   Expected response when Ollama is running:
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

## Alternative Models (swap anytime in .env)

| Model | Size | Speed | Quality |
|-------|------|-------|---------|
| `llama3.1` | ~4 GB | medium | high |
| `mistral` | ~4 GB | fast | good |
| `phi3` | ~2.3 GB | very fast | decent |
| `llama3.2` | ~2 GB | fastest | basic |

```
ollama pull mistral
# then in .env:
OLLAMA_MODEL=mistral
```

## Running Tests (no Ollama server required)

All unit/integration tests use mocks — Ollama does NOT need to be running:

```
pip install -r requirements.txt
pytest tests/ -v
```

## Live End-to-End Test (Ollama must be running)

```
ollama serve          # terminal 1
ollama pull llama3.1  # terminal 1 (first time only)
python scripts/test_live.py  # terminal 2
```
