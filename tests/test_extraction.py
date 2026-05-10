"""Tests for the Summarizer."""

import pytest
from src.extraction.summarizer import Summarizer
from src.llm.mock_llm import MockLLM
from src.models import MeetingRecord


SAMPLE_TEXT = """
Release Readiness Review
Date: 2026-04-28

Sarah [PM]: The team decided to proceed with the v4.2.0 release on Friday.
Marcus [Eng]: We agreed to run a dry run of the migration script first.
Devon [DevOps]: The staging environment will be restored by 2 PM.
Priya [QA]: We confirmed the test suite is passing.
"""


class TestSummarizer:
    def setup_method(self):
        self.llm = MockLLM()
        self.summarizer = Summarizer(self.llm)

    def test_summarize_returns_meeting_record(self):
        result = self.summarizer.summarize(SAMPLE_TEXT, "test_meeting.txt")
        assert isinstance(result, MeetingRecord)

    def test_record_has_required_fields(self):
        result = self.summarizer.summarize(SAMPLE_TEXT, "test.txt")
        assert result.meeting_title
        assert result.summary
        assert result.source_file == "test.txt"
        assert isinstance(result.key_points, list)

    def test_source_file_preserved(self):
        result = self.summarizer.summarize(SAMPLE_TEXT, "my_meeting.txt")
        assert result.source_file == "my_meeting.txt"

    def test_date_extracted(self):
        result = self.summarizer.summarize(SAMPLE_TEXT, "test.txt")
        assert result.meeting_date == "2026-04-28"

    def test_handles_empty_transcript(self):
        result = self.summarizer.summarize("Hello.", "empty.txt")
        assert isinstance(result, MeetingRecord)

    def test_real_sample_transcripts(self):
        from pathlib import Path
        sample_dir = Path(__file__).parent.parent / "sample_transcripts"
        for txt_file in sample_dir.glob("*.txt"):
            text = txt_file.read_text(encoding="utf-8")
            result = self.summarizer.summarize(text, txt_file.name)
            assert isinstance(result, MeetingRecord)
            assert result.meeting_title
            assert result.summary

    def test_key_points_are_strings(self):
        result = self.summarizer.summarize(SAMPLE_TEXT, "test.txt")
        for point in result.key_points:
            assert isinstance(point, str)
            assert len(point) > 0
