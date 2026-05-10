"""Tests for the MockLLM implementation."""

import json
import pytest
from src.llm.mock_llm import MockLLM


SAMPLE_TRANSCRIPT = """
Release Readiness Review
Date: 2026-04-28

Sarah [PM]: Today we're reviewing the go/no-go for v4.2.0.
Marcus [Eng]: We decided to proceed with the release. The team agreed to defer CSV export.
Devon [DevOps]: We confirmed the deployment window is Friday midnight.
Priya [QA]: The staging environment has been restored and tests are passing.
"""


class TestMockLLMInit:
    def test_instantiation(self):
        llm = MockLLM()
        assert llm is not None

    def test_implements_base_llm(self):
        from src.llm.base import BaseLLM
        assert isinstance(MockLLM(), BaseLLM)


class TestMockLLMComplete:
    def setup_method(self):
        self.llm = MockLLM()

    def test_complete_returns_string(self):
        result = self.llm.complete("Some prompt text")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_summary_prompt_returns_valid_json(self):
        prompt = (
            "Summarize this meeting transcript.\n\nTranscript:\n"
            + SAMPLE_TRANSCRIPT
            + '\nReturn JSON with meeting_title, meeting_date, summary, key_points.'
        )
        result = self.llm.complete(prompt)
        data = json.loads(result)
        assert "meeting_title" in data
        assert "meeting_date" in data
        assert "summary" in data
        assert "key_points" in data
        assert isinstance(data["key_points"], list)

    def test_date_extracted_correctly(self):
        prompt = "Summarize.\n\nTranscript:\n" + SAMPLE_TRANSCRIPT
        result = self.llm.complete(prompt)
        data = json.loads(result)
        assert data["meeting_date"] == "2026-04-28"

    def test_deterministic_on_same_input(self):
        prompt = "Summarize.\n\nTranscript:\n" + SAMPLE_TRANSCRIPT
        assert self.llm.complete(prompt) == self.llm.complete(prompt)

    def test_empty_transcript_handled_gracefully(self):
        prompt = "Summarize.\n\nTranscript:\n"
        result = self.llm.complete(prompt)
        assert isinstance(result, str)
        data = json.loads(result)
        assert "summary" in data

    def test_real_transcript(self):
        from pathlib import Path
        sample_dir = Path(__file__).parent.parent / "sample_transcripts"
        transcript_file = sample_dir / "release_readiness_meeting.txt"
        if not transcript_file.exists():
            pytest.skip("Sample transcript not found")

        text = transcript_file.read_text(encoding="utf-8")
        prompt = "Summarize.\n\nTranscript:\n" + text
        result = self.llm.complete(prompt)
        data = json.loads(result)
        assert "meeting_title" in data
        assert "summary" in data
        assert isinstance(data.get("key_points"), list)
