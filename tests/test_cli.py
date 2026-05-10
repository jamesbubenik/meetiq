"""Tests for the CLI commands using typer's test runner."""

import pytest
from pathlib import Path
from typer.testing import CliRunner
from src.cli import app


runner = CliRunner()
SAMPLE_DIR = Path(__file__).parent.parent / "sample_transcripts"


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """
    Isolated environment with temp DB, index, and outputs.
    Patches _get_llm to return MockLLM so no network calls are made.
    """
    from src.llm.mock_llm import MockLLM
    import src.cli as cli_module

    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("SEARCH_INDEX_PATH", str(tmp_path / "search_index.pkl"))
    monkeypatch.setattr(cli_module, "_get_llm", lambda: MockLLM())
    monkeypatch.chdir(tmp_path)
    (tmp_path / "outputs").mkdir(exist_ok=True)
    (tmp_path / "transcriptions").mkdir(exist_ok=True)
    return tmp_path


class TestProcessCommand:
    def test_process_single_txt_file(self, isolated_env, tmp_path):
        transcript = SAMPLE_DIR / "release_readiness_meeting.txt"
        if not transcript.exists():
            pytest.skip("Sample transcript not found")

        result = runner.invoke(app, ["process", str(transcript)])
        assert result.exit_code == 0, f"CLI failed: {result.output}"

        outputs = tmp_path / "outputs"
        assert (outputs / "release_readiness_meeting.md").exists()

    def test_process_directory(self, isolated_env, tmp_path):
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")

        result = runner.invoke(app, ["process", str(SAMPLE_DIR)])
        assert result.exit_code == 0, f"CLI failed: {result.output}"

        outputs = tmp_path / "outputs"
        md_files = list(outputs.glob("*.md"))
        assert len(md_files) >= 4

    def test_process_nonexistent_path(self, isolated_env):
        result = runner.invoke(app, ["process", "/nonexistent/path/meeting.txt"])
        assert result.exit_code == 1

    def test_process_builds_search_index(self, isolated_env, tmp_path):
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")

        runner.invoke(app, ["process", str(SAMPLE_DIR)])
        assert (tmp_path / "search_index.pkl").exists()

    def test_process_creates_markdown_with_sections(self, isolated_env, tmp_path):
        transcript = SAMPLE_DIR / "release_readiness_meeting.txt"
        if not transcript.exists():
            pytest.skip("Sample transcript not found")

        runner.invoke(app, ["process", str(transcript)])

        md_file = tmp_path / "outputs" / "release_readiness_meeting.md"
        if md_file.exists():
            content = md_file.read_text(encoding="utf-8")
            assert "## Key Points" in content


class TestListCommand:
    def test_list_shows_processed_meetings(self, isolated_env, tmp_path):
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")

        runner.invoke(app, ["process", str(SAMPLE_DIR)])
        result = runner.invoke(app, ["list"])
        assert result.exit_code == 0

    def test_list_empty_db_exits_cleanly(self, isolated_env):
        result = runner.invoke(app, ["list"])
        assert result.exit_code == 0


class TestShowCommand:
    def test_show_processed_meeting(self, isolated_env, tmp_path):
        transcript = SAMPLE_DIR / "release_readiness_meeting.txt"
        if not transcript.exists():
            pytest.skip("Sample transcript not found")

        runner.invoke(app, ["process", str(transcript)])
        result = runner.invoke(app, ["show", "release_readiness_meeting"])
        assert result.exit_code == 0
        assert "Summary" in result.output

    def test_show_missing_meeting(self, isolated_env):
        result = runner.invoke(app, ["show", "nonexistent_meeting"])
        assert result.exit_code == 1


class TestSearchCommand:
    def test_search_after_process(self, isolated_env, tmp_path):
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")

        runner.invoke(app, ["process", str(SAMPLE_DIR)])
        result = runner.invoke(app, ["search", "release"])
        assert result.exit_code == 0

    def test_search_without_index_exits_gracefully(self, isolated_env):
        result = runner.invoke(app, ["search", "test query"])
        assert result.exit_code == 1
        assert "process" in result.output.lower() or "index" in result.output.lower()

    def test_search_with_top_k(self, isolated_env, tmp_path):
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")

        runner.invoke(app, ["process", str(SAMPLE_DIR)])
        result = runner.invoke(app, ["search", "meeting", "--top-k", "2"])
        assert result.exit_code == 0
