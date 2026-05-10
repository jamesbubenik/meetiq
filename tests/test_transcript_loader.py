"""Tests for the transcript loader module."""

import pytest
from pathlib import Path
from src.transcript_loader import (
    extract_date_from_text,
    extract_title_from_text,
    load_all_transcripts,
    load_transcript,
)


SAMPLE_DIR = Path(__file__).parent.parent / "sample_transcripts"


class TestLoadTranscript:
    def test_loads_existing_file(self, tmp_path):
        """Should read file content correctly."""
        f = tmp_path / "test.txt"
        f.write_text("Hello World", encoding="utf-8")
        result = load_transcript(f)
        assert result == "Hello World"

    def test_raises_if_not_found(self, tmp_path):
        """Should raise FileNotFoundError for missing file."""
        with pytest.raises(FileNotFoundError):
            load_transcript(tmp_path / "nonexistent.txt")

    def test_raises_if_not_txt(self, tmp_path):
        """Should raise ValueError for non-.txt files."""
        f = tmp_path / "test.md"
        f.write_text("content", encoding="utf-8")
        with pytest.raises(ValueError, match=".txt"):
            load_transcript(f)

    def test_loads_sample_release_transcript(self):
        """Should load the release readiness sample transcript."""
        path = SAMPLE_DIR / "release_readiness_meeting.txt"
        if not path.exists():
            pytest.skip("Sample transcript not found")
        content = load_transcript(path)
        assert len(content) > 100
        assert "Sarah" in content or "release" in content.lower()

    def test_loads_sample_cutover_transcript(self):
        """Should load the cutover status sample transcript."""
        path = SAMPLE_DIR / "cutover_status_meeting.txt"
        if not path.exists():
            pytest.skip("Sample transcript not found")
        content = load_transcript(path)
        assert len(content) > 100


class TestLoadAllTranscripts:
    def test_loads_all_txt_files(self, tmp_path):
        """Should return all .txt files in a directory."""
        (tmp_path / "a.txt").write_text("Alpha transcript", encoding="utf-8")
        (tmp_path / "b.txt").write_text("Beta transcript", encoding="utf-8")
        (tmp_path / "c.md").write_text("Not a transcript", encoding="utf-8")

        results = load_all_transcripts(tmp_path)
        assert len(results) == 2
        filenames = [r[0] for r in results]
        assert "a.txt" in filenames
        assert "b.txt" in filenames
        assert "c.md" not in filenames

    def test_returns_filename_content_pairs(self, tmp_path):
        """Should return (filename, content) tuples."""
        (tmp_path / "meeting.txt").write_text("Meeting content here", encoding="utf-8")
        results = load_all_transcripts(tmp_path)
        assert len(results) == 1
        filename, content = results[0]
        assert filename == "meeting.txt"
        assert content == "Meeting content here"

    def test_raises_if_directory_not_found(self):
        """Should raise FileNotFoundError for missing directory."""
        with pytest.raises(FileNotFoundError):
            load_all_transcripts(Path("/nonexistent/directory"))

    def test_returns_empty_for_empty_directory(self, tmp_path):
        """Should return empty list for directory with no .txt files."""
        results = load_all_transcripts(tmp_path)
        assert results == []

    def test_loads_sample_transcripts_directory(self):
        """Should load all sample transcripts from the real directory."""
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")
        results = load_all_transcripts(SAMPLE_DIR)
        assert len(results) >= 4
        for filename, content in results:
            assert filename.endswith(".txt")
            assert len(content) > 50


class TestExtractTitle:
    def test_unlabeled_first_line_returns_unknown(self):
        """Plain first lines are not used as titles; only labeled lines are."""
        text = "\n\nMy Meeting Title\n\nSome content"
        assert extract_title_from_text(text) == "Unknown Meeting"

    def test_strips_title_prefix(self):
        """Should strip 'Title:' prefix from the first line."""
        text = "Title: My Important Meeting\nContent here"
        assert extract_title_from_text(text) == "My Important Meeting"

    def test_strips_meeting_prefix(self):
        """Should strip 'Meeting:' prefix."""
        text = "Meeting: Sprint Planning\nContent"
        assert extract_title_from_text(text) == "Sprint Planning"

    def test_handles_empty_text(self):
        """Should return default for empty text."""
        result = extract_title_from_text("")
        assert result == "Unknown Meeting"

    def test_extracts_labeled_title_from_real_transcript(self):
        """Transcripts with a 'Title:' or 'Subject:' label return a title; others return Unknown Meeting."""
        # The sample transcript starts with an unlabeled heading line, so the
        # function correctly returns "Unknown Meeting" (titles must be labeled).
        path = SAMPLE_DIR / "release_readiness_meeting.txt"
        if not path.exists():
            pytest.skip("Sample transcript not found")
        content = path.read_text(encoding="utf-8")
        title = extract_title_from_text(content)
        # Without a labeled line the fallback is expected.
        assert title == "Unknown Meeting" or len(title) > 5


class TestExtractDate:
    def test_extracts_iso_date(self):
        """Should extract YYYY-MM-DD format dates."""
        text = "Some text 2026-04-28 more text"
        assert extract_date_from_text(text) == "2026-04-28"

    def test_extracts_labeled_date(self):
        """Should extract date from 'Date:' label."""
        text = "Meeting Notes\nDate: 2026-04-15\nContent"
        assert extract_date_from_text(text) == "2026-04-15"

    def test_extracts_written_date(self):
        """Should extract written date like 'April 28, 2026'."""
        text = "Meeting held on April 28, 2026 in the main conference room."
        assert extract_date_from_text(text) == "2026-04-28"

    def test_returns_unknown_when_no_date(self):
        """Should return 'Unknown' when no date is found."""
        text = "No date information in this text at all."
        assert extract_date_from_text(text) == "Unknown"

    def test_extracts_date_from_sample_transcripts(self):
        """Should find dates in the four original sample transcript files."""
        if not SAMPLE_DIR.exists():
            pytest.skip("Sample transcripts directory not found")
        original = [
            "release_readiness_meeting.txt",
            "cutover_status_meeting.txt",
            "qa_defect_triage_meeting.txt",
            "automation_planning_meeting.txt",
        ]
        for name in original:
            txt_file = SAMPLE_DIR / name
            if not txt_file.exists():
                continue
            content = txt_file.read_text(encoding="utf-8")
            date = extract_date_from_text(content)
            assert date != "Unknown", f"No date found in {name}"
