# Local LLM Setup Guide

This project works out of the box with the built-in **MockLLM** (no setup required). To get higher-quality extraction using a real language model running locally, follow the steps below.

## Option 1: LM Studio (Recommended for Beginners)

LM Studio provides a GUI for downloading and running local models with an OpenAI-compatible API.

### Steps

1. **Download LM Studio**: https://lmstudio.ai/
2. **Install and launch** LM Studio
3. **Download a model** — recommended options for this use case:
   - `mistralai/Mistral-7B-Instruct-v0.3` (good balance of speed and quality)
   - `microsoft/Phi-3-mini-4k-instruct` (fast, good for structured output)
   - `meta-llama/Meta-Llama-3-8B-Instruct` (higher quality, needs more VRAM)
4. **Start the local server**:
   - Go to "Local Server" tab
   - Select your downloaded model
   - Click "Start Server"
   - Default URL: `http://localhost:1234/v1`
5. **Configure the project**:
   ```bash
   # Set environment variable
   export LLM_MODE=openai_compatible
   # Or create a .env file:
   echo "LLM_MODE=openai_compatible" > .env
   echo "OPENAI_BASE_URL=http://localhost:1234/v1" >> .env
   echo "OPENAI_MODEL=your-model-name" >> .env
   ```
6. **Run the pipeline**:
   ```bash
   python -m src.cli analyze sample_transcripts/release_readiness_meeting.txt
   ```

## Option 2: Ollama

Ollama is a lightweight CLI tool for running local models.

### Steps

1. **Install Ollama**: https://ollama.ai/
   ```bash
   # macOS/Linux
   curl -fsSL https://ollama.ai/install.sh | sh
   # Windows: download installer from https://ollama.ai/download
   ```

2. **Pull a model**:
   ```bash
   ollama pull mistral
   # or
   ollama pull llama3
   # or
   ollama pull phi3
   ```

3. **Start Ollama with OpenAI compatibility**:
   ```bash
   OLLAMA_HOST=0.0.0.0 ollama serve
   ```
   The OpenAI-compatible endpoint is at `http://localhost:11434/v1`

4. **Configure the project**:
   ```bash
   export LLM_MODE=openai_compatible
   export OPENAI_BASE_URL=http://localhost:11434/v1
   export OPENAI_MODEL=mistral
   ```

5. **Run**:
   ```bash
   python -m src.cli analyze-all sample_transcripts/
   ```

## Option 3: vLLM (For High-Performance Inference)

vLLM is optimized for throughput and works well for batch processing multiple transcripts.

### Steps

1. **Install vLLM** (requires NVIDIA GPU):
   ```bash
   pip install vllm
   ```

2. **Start the server**:
   ```bash
   python -m vllm.entrypoints.openai.api_server \
       --model mistralai/Mistral-7B-Instruct-v0.3 \
       --port 8000
   ```

3. **Configure**:
   ```bash
   export LLM_MODE=openai_compatible
   export OPENAI_BASE_URL=http://localhost:8000/v1
   export OPENAI_MODEL=mistralai/Mistral-7B-Instruct-v0.3
   ```

## Model Selection Guide

| Model | VRAM Required | Speed | Quality | Best For |
|-------|---------------|-------|---------|----------|
| Phi-3 Mini (3.8B) | 4 GB | Fast | Good | Quick iteration, low-resource |
| Mistral 7B Instruct | 8 GB | Medium | Very Good | General use, balanced |
| Llama 3 8B Instruct | 8 GB | Medium | Very Good | Structured JSON output |
| Llama 3 70B Instruct | 40+ GB | Slow | Excellent | Highest quality |
| Mixtral 8x7B | 24+ GB | Medium | Excellent | Complex reasoning |

## Configuration Reference

All LLM settings can be controlled via environment variables or `config/settings.yml`.

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_MODE` | `mock` | `mock` or `openai_compatible` |
| `OPENAI_BASE_URL` | `http://localhost:1234/v1` | API endpoint URL |
| `OPENAI_API_KEY` | `not-needed-for-local` | API key (any non-empty string for local) |
| `OPENAI_MODEL` | `local-model` | Model identifier |
| `DB_PATH` | `meetiq.db` | SQLite database path |
| `SEARCH_INDEX_PATH` | `search_index.pkl` | Search index path |

### `.env` File (Recommended)

Copy `.env.example` to `.env` and fill in your values:
```bash
cp .env.example .env
```

Edit `.env`:
```ini
LLM_MODE=openai_compatible
OPENAI_BASE_URL=http://localhost:1234/v1
OPENAI_API_KEY=not-needed-for-local
OPENAI_MODEL=mistral-7b-instruct
```

## Troubleshooting

### "Could not connect to LLM server"
- Verify your model server is running: `curl http://localhost:1234/v1/models`
- Check the `OPENAI_BASE_URL` matches your server's actual address
- Try `LLM_MODE=mock` to confirm the rest of the pipeline works

### Slow inference
- Use a smaller quantized model (e.g., Q4_K_M quantization)
- Reduce `max_tokens` in `OpenAICompatibleClient` (default: 2048)
- Process transcripts one at a time instead of `analyze-all`

### Poor extraction quality
- Try a larger model or different quantization level
- Reduce temperature to 0.05 or lower
- Check that your model supports instruction-following (use Instruct variants)
- Review prompt templates in `config/prompts.yml` and adjust for your model

### JSON parsing errors
- Some models add preamble like "Sure! Here's the JSON:" before the actual JSON
- The `Summarizer._extract_json()` method handles this with multiple fallback strategies
- If extraction consistently fails, try wrapping the prompt with "Respond ONLY with raw JSON, no commentary."
