# Contributing

Thank you for your interest in this project.

## Development setup

```bash
git clone https://github.com/jamesbubenik/meetiq.git
cd meetiq

python -m venv .venv
source .venv/bin/activate      # Linux / macOS
.venv\Scripts\activate         # Windows

pip install -r requirements.txt -r requirements-dev.txt
```

## Running tests

All tests run offline — no LLM server, no audio files, no network required.

```bash
pytest tests/ -v
```

## Project conventions

| Area | Convention |
|------|-----------|
| Python | 3.11+ |
| Models | Pydantic v2 (`model_dump`, `model_validate_json`) |
| Paths | Always use `pathlib.Path`; never hardcode absolute paths |
| LLM in tests | Always mock via `MockLLM`; never call real endpoints |
| Processing | All file jobs must go through `src/processing_queue.py` |
| Types | Full type hints on all public functions |

## Adding a feature

1. Write tests first in `tests/test_<module>.py`
2. Implement in `src/`
3. Run `pytest tests/ -v` — all tests must pass
4. Update `AGENTS.md` if CLI commands or architecture change

## Submitting a pull request

- Keep PRs focused on a single concern
- Ensure `pytest tests/ -v` passes locally before opening a PR
- Describe *why* the change is needed, not just what it does
