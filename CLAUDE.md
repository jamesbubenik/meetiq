# CLAUDE.md

Instructions for Claude Code when working in this repository.

## Project Overview

MeetIQ is a Python pipeline that takes MP3 (or other audio)
files, transcribes them with Whisper, summarizes them with a local LLM, and stores
the results organized by filename. No cloud APIs are required.

## Quick Setup

```bash
pip install -r requirements.txt -r requirements-dev.txt
```

## Test Commands

```bash
pytest tests/ -v                  # run all tests
pytest tests/test_cli.py -v       # CLI tests only
pytest tests/test_extraction.py -v  # extraction tests only
```

## CLI Commands

```bash
python -m src.cli process recordings/          # process all files in a directory
python -m src.cli process recordings/foo.mp3   # process a single audio file
python -m src.cli list                         # list all stored meetings
python -m src.cli show foo                     # show meeting by filename stem
python -m src.cli search "project update"      # search across transcripts
```

## Architecture Notes

- `src/models.py` — Pydantic v2 models (MeetingRecord, MeetingMetadata, TranscriptChunk)
- `src/llm/mock_llm.py` — offline rule-based LLM (used in all tests)
- `src/extraction/summarizer.py` — calls LLM and maps response to MeetingRecord
- `src/storage/sqlite_store.py` — SQLite persistence
- `src/storage/search_index.py` — TF-IDF search (scikit-learn)
- `src/transcription/local_whisper_client.py` — local Whisper CLI wrapper
- `src/transcription/whisper_client.py` — OpenAI-compatible Whisper HTTP client
- `src/reporting/markdown_reporter.py` — generates .md reports
- `src/reporting/json_reporter.py` — generates .json reports
- `src/cli.py` — Typer CLI with process / list / show / search commands
- `config/prompts.yml` — summary prompt template
- `config/settings.yml` — default settings

## Data Flow

```
MP3 / audio file → Whisper → transcript .txt → Summarizer → MeetingRecord
                                     ↓                            ↓
                              transcriptions/               SQLite + search_index.pkl
                                                                  ↓
                                                          outputs/{stem}.md / .json
```

## Key Constraints

1. All tests must pass offline (no network calls)
2. Use Pydantic v2 syntax throughout (model_dump, model_validate_json, Field, etc.)
3. MockLLM must return valid JSON for summary prompts
4. The search index must be saved after process and loaded on search
5. Output files go to `outputs/` (created automatically)
6. Transcription saves .txt files to `transcriptions/` (created automatically)
7. Primary key for meetings is the filename stem
8. Never hardcode absolute paths — use Path(__file__).parent patterns

## File Naming Conventions

- Models: `src/models.py`
- LLM backends: `src/llm/{provider}.py`
- Transcription clients: `src/transcription/{client}.py`
- Tests: `tests/test_{module}.py`
- Output reports: `outputs/{transcript_stem}.{md|json}`
- Saved transcripts: `transcriptions/{stem}.txt`

## Common Gotchas

- The SQLite DB path is resolved relative to CWD, not the src/ directory
- The search index path is also CWD-relative
- `Summarizer._extract_json()` has three fallback strategies — keep them all
- `MockLLM._extract_transcript_from_prompt()` strips text after cutoff markers
- `SQLiteStore.get_record_by_stem()` looks up by filename stem (no extension)
