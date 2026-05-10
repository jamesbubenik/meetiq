# AGENTS.md

Agent instructions for working with the MeetIQ codebase.

## Setup

```bash
pip install -r requirements.txt -r requirements-dev.txt
```

## Running Tests

```bash
pytest tests/ -v                    # all tests
pytest tests/ -v --tb=short        # shorter tracebacks
pytest tests/test_cli.py -v        # single file
pytest -k "test_search" -v         # filter by name
```

All tests run offline using `MockLLM` — no LLM server or network access required.

## CLI Commands

```bash
# Process an audio file or directory of files (requires a running LLM server)
python -m src.cli process recordings/
python -m src.cli process recordings/meeting.mp3

# List all stored meetings
python -m src.cli list

# Show a meeting summary by filename stem
python -m src.cli show 20260428_standup

# Search across all transcript chunks
python -m src.cli search "action items"
python -m src.cli search "release risk" --top-k 10

# Watch the LISTEN/ directory for new audio files
python -m src.cli listen
```

## Key Constraints

- Never make network calls in tests — always use `MockLLM`
- All Pydantic models use v2 syntax (`model_dump`, `model_validate_json`, `Field`, etc.)
- The `outputs/` directory is created automatically — never hardcode absolute paths
- Use `Path(__file__).parent` patterns for paths relative to source files
- Settings load from `config/settings.yml`; env vars take precedence
- DB path and search index path are CWD-relative by default (overridable via env)
- All processing (GUI uploads + LISTEN watcher) routes through the singleton
  `ProcessingQueue` in `src/processing_queue.py` — never spawn threads directly

## Architecture Notes

```
src/
  cli.py                   — Typer CLI (process / list / show / search / listen)
  models.py                — Pydantic v2 models (MeetingRecord, MeetingMetadata, ...)
  processing_queue.py      — Singleton queue ensuring serial file processing
  watcher.py               — LISTEN directory watcher (uses processing_queue)
  chunking.py              — Text chunking for search indexing
  transcript_loader.py     — Transcript date/title parsing utilities
  llm/
    base.py                — BaseLLM abstract class
    mock_llm.py            — Offline rule-based LLM (used in all tests)
    openai_compatible_client.py — OpenAI-compatible HTTP client
  extraction/
    summarizer.py          — Calls LLM, parses response → MeetingRecord
  storage/
    sqlite_store.py        — SQLite persistence
    search_index.py        — TF-IDF search (scikit-learn)
  transcription/
    local_whisper_client.py — Local Whisper CLI wrapper
    whisper_client.py      — Whisper HTTP API client
  reporting/
    markdown_reporter.py   — Generates .md reports
    json_reporter.py       — Generates .json reports
  dashboard/
    streamlit_app.py       — Streamlit web UI
```

## Adding Extractors

1. Create `src/extraction/my_extractor.py` implementing an `extract(text: str) -> list` interface
2. Import it in `src/extraction/__init__.py`
3. Add tests in `tests/test_extraction.py`
4. Call it from `Summarizer.summarize()` if it should run on every meeting
