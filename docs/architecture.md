# Architecture

## Overview

The MeetIQ pipeline is designed as a modular, local-first system. Every component can run without external API calls or cloud services. The LLM backend is swappable: use the included MockLLM for offline/CI use, or plug in any OpenAI-compatible server (LM Studio, Ollama, vLLM) for higher-quality extraction.

## Component Diagram

```
Transcript Files (.txt)
        │
        ▼
┌─────────────────────┐
│  transcript_loader  │  Reads files, extracts title & date
└─────────────────────┘
        │
        ▼
┌─────────────────────┐
│     chunking.py     │  Splits text into overlapping word-chunks
└─────────────────────┘
        │
   ┌────┴────────────────────────┐
   │                             │
   ▼                             ▼
┌──────────────┐        ┌──────────────────┐
│ SearchIndex  │        │    Summarizer    │
│  (TF-IDF)   │        │  (LLM-powered)  │
└──────────────┘        └──────────────────┘
       │                         │
       ▼                         ▼
┌──────────────┐        ┌──────────────────┐
│  search.pkl  │        │  MeetingAnalysis │
│  (on disk)  │        │  (Pydantic model)│
└──────────────┘        └──────────────────┘
                                 │
                    ┌────────────┴────────────┐
                    │                         │
                    ▼                         ▼
           ┌──────────────┐         ┌────────────────┐
           │  SQLiteStore │         │   Reporters    │
           │  (metadata + │         │  (Markdown,    │
           │   analyses)  │         │   JSON)        │
           └──────────────┘         └────────────────┘
```

## Module Breakdown

### `src/transcript_loader.py`
Entry point for all text data. Reads `.txt` files and applies regex-based extraction to pull meeting title and date without any LLM calls. Handles multiple date formats (ISO 8601, labeled fields, written month names).

### `src/chunking.py`
Splits transcript text into overlapping word-count windows. Overlap ensures that context at chunk boundaries is not lost. Chunks are used exclusively by the search index, not by the LLM (which receives the full transcript).

### `src/llm/`
Abstract base class (`BaseLLM`) with two concrete implementations:

- **MockLLM**: Fully offline rule-based extraction. Uses regex keyword matching to identify decisions, action items, risks, and issues. Returns deterministic JSON. No network I/O.
- **OpenAICompatibleClient**: Sends structured prompts to any OpenAI-compatible REST endpoint. Handles connection errors gracefully with clear error messages.

### `src/extraction/`
Two layers of extraction:

1. **Summarizer** — orchestrates the full LLM-based pipeline, calls the LLM, parses JSON responses, and maps results to Pydantic models with fallbacks.
2. **Individual extractors** (ActionItemExtractor, DecisionExtractor, RiskExtractor, HealthScoreExtractor) — standalone rule-based extractors that can be used without an LLM.

### `src/storage/`

- **SQLiteStore**: Single-file SQLite database storing meeting metadata and full analyses serialized as JSON. Uses Pydantic's `model_dump_json()` and `model_validate_json()` for round-tripping.
- **SearchIndex**: TF-IDF index built from transcript chunks using scikit-learn. Persisted to disk as a pickle file for reuse across CLI invocations.

### `src/reporting/`
Two reporter classes:
- **MarkdownReporter**: Generates human-readable reports with tables for action items, risks, and issues. Supports both per-meeting and consolidated views.
- **JsonReporter**: Generates machine-readable JSON output using Pydantic's serialization.

### `src/cli.py`
Typer-based CLI with five commands (`ingest`, `analyze`, `analyze-all`, `search`, `report`). Uses `rich` for formatted terminal output. Reads configuration from `config/settings.yml` and environment variables (with env vars taking precedence).

### `src/dashboard/streamlit_app.py`
Optional web dashboard built with Streamlit. Reads directly from the SQLiteStore and SearchIndex. Provides portfolio overview, per-meeting drill-down, action item tracking, risk/issue views, and semantic search.

## Data Flow

```
1. INGEST
   load_all_transcripts() → chunk_text() → SearchIndex.add_chunks() → save index
   extract_title/date() → MeetingMetadata → SQLiteStore.save_meeting_metadata()

2. ANALYZE
   load_transcript() → Summarizer.analyze() → MeetingAnalysis
   → SQLiteStore.save_analysis()
   → MarkdownReporter.generate_meeting_report() → outputs/meeting.md
   → JsonReporter.generate_meeting_report() → outputs/meeting.json

3. SEARCH
   SearchIndex.load() → SearchIndex.search(query) → ranked chunks

4. REPORT
   SQLiteStore.get_all_analyses() → MarkdownReporter.generate_consolidated_report()
   → outputs/consolidated_report.md + .json
```

## Design Decisions

### Why word-count chunking?
Word-count chunking produces more predictable chunk sizes than character-count chunking for English prose. This matters for TF-IDF because very short chunks have sparse vectors.

### Why TF-IDF over embeddings?
TF-IDF requires no GPU, no model download, and no network access. It is sufficient for keyword-heavy meeting transcripts where exact term matching matters. Embedding-based search can be added as a future enhancement without changing the `SearchIndex` interface.

### Why pickle for the index?
Pickle allows saving the entire scikit-learn `TfidfVectorizer` (including vocabulary) and the fitted matrix in a single file. The alternative (saving vocabulary as JSON + matrix as npz) adds complexity without meaningful benefit for this use case.

### Why SQLite?
SQLite is serverless, zero-configuration, and ships with Python's standard library. The entire meeting database is a single portable file. For a local-first tool, this is the right tradeoff.
