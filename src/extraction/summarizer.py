"""Meeting transcript summarizer — calls the LLM and parses the result."""

import json
import re
from pathlib import Path

import yaml

from src.llm.base import BaseLLM
from src.models import MeetingRecord
from src.transcript_loader import date_from_stem, extract_date_from_text, extract_title_from_text


def _load_prompts() -> dict:
    prompts_path = Path(__file__).parent.parent.parent / "config" / "prompts.yml"
    if prompts_path.exists():
        with open(prompts_path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    return {}


class Summarizer:
    """Calls the LLM with a summary prompt and maps the result to a MeetingRecord."""

    def __init__(self, llm: BaseLLM):
        self.llm = llm
        self._prompts = _load_prompts()

    def summarize(self, transcript_text: str, source_file: str) -> MeetingRecord:
        prompt = self._build_prompt(transcript_text)
        system_prompt = self._prompts.get("summary", {}).get("system", "")
        raw_response = self.llm.complete(prompt, system_prompt=system_prompt)
        record = self._parse_response(raw_response, transcript_text, source_file)
        # Filename date takes priority over whatever the LLM extracted.
        stem_date = date_from_stem(Path(source_file).stem)
        if stem_date != "Unknown":
            record = record.model_copy(update={"meeting_date": stem_date})
        return record

    def _build_prompt(self, transcript: str) -> str:
        try:
            template = self._prompts["summary"]["prompt"]
            return template.format(transcript=transcript)
        except (KeyError, TypeError):
            return f"Summarize the following meeting transcript.\n\nTranscript:\n{transcript}"

    def _parse_response(
        self, raw_response: str, transcript_text: str, source_file: str
    ) -> MeetingRecord:
        # Try JSON first — supports any prompt variant that returns structured data.
        data = self._extract_json(raw_response)
        if data is not None:
            return MeetingRecord(
                meeting_title=data.get("meeting_title") or extract_title_from_text(transcript_text),
                meeting_date=data.get("meeting_date") or extract_date_from_text(transcript_text),
                source_file=source_file,
                summary=data.get("summary", "No summary available."),
                key_points=[str(p) for p in data.get("key_points", []) if p],
            )

        # Non-JSON response (e.g. Markdown output from the default prompt).
        # Store the full response as the summary body; title/date come from the transcript.
        return MeetingRecord(
            meeting_title=extract_title_from_text(transcript_text),
            meeting_date=extract_date_from_text(transcript_text),
            source_file=source_file,
            summary=raw_response.strip() or "No summary available.",
            key_points=[],
        )

    def _extract_json(self, text: str) -> dict | None:
        """Try multiple strategies to extract a JSON object from text."""
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass

        code_block = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if code_block:
            try:
                return json.loads(code_block.group(1))
            except json.JSONDecodeError:
                pass

        brace_match = re.search(r"\{.*\}", text, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(0))
            except json.JSONDecodeError:
                pass

        return None
