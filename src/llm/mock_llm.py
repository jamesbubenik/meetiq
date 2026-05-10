"""
Mock LLM implementation using rule-based extraction.
No network calls — fully local and deterministic.
"""

import json
import re
from src.llm.base import BaseLLM


class MockLLM(BaseLLM):
    """
    Rule-based LLM that summarizes meeting transcripts without network calls.
    Returns JSON with meeting_title, meeting_date, summary, and key_points.
    """

    def complete(self, prompt: str, system_prompt: str = "") -> str:
        transcript = self._extract_transcript_from_prompt(prompt)
        return self._summarize(transcript)

    def _extract_transcript_from_prompt(self, prompt: str) -> str:
        match = re.search(r"Transcript:\s*\n(.*)", prompt, re.DOTALL | re.IGNORECASE)
        if match:
            transcript_text = match.group(1).strip()
            for cutoff in ["\nRespond with", "\nReturn a", "\nReturn JSON"]:
                idx = transcript_text.find(cutoff)
                if idx != -1:
                    transcript_text = transcript_text[:idx]
            return transcript_text.strip()
        return prompt

    def _summarize(self, text: str) -> str:
        from src.transcript_loader import extract_date_from_text, extract_title_from_text

        title = extract_title_from_text(text)
        date = extract_date_from_text(text)
        summary = self._build_summary(text, title)
        key_points = self._extract_key_points(text)

        return json.dumps({
            "meeting_title": title,
            "meeting_date": date,
            "summary": summary,
            "key_points": key_points,
        }, indent=2)

    def _build_summary(self, text: str, title: str) -> str:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        sentence_count = len([l for l in lines if len(l) > 20])

        parts = [f"This meeting covered topics related to {title.lower().rstrip('.')}."]

        agreed = [l for l in lines if re.search(r"\b(agreed|decided|confirmed|approved)\b", l, re.I)]
        if agreed:
            parts.append(f"Key outcomes were discussed and decisions were reached.")

        if sentence_count > 5:
            parts.append(f"The discussion spanned {sentence_count} exchanges.")

        return " ".join(parts[:3])

    def _extract_key_points(self, text: str) -> list[str]:
        patterns = [
            r"(?:we\s+)?decided\s+(?:to\s+)?(.+?)(?:\.|$)",
            r"(?:team\s+)?agreed\s+(?:to\s+)?(.+?)(?:\.|$)",
            r"confirmed\s+(?:that\s+)?(.+?)(?:\.|$)",
            r"(?:will\s+proceed|going\s+forward)\s+(?:with\s+)?(.+?)(?:\.|$)",
            r"(?:key\s+)?(?:point|topic|agenda)[:\s]+(.+?)(?:\.|$)",
        ]
        points = []
        seen = set()
        for line in text.splitlines():
            line_clean = line.strip()
            if not line_clean or len(line_clean) < 15:
                continue
            for pattern in patterns:
                match = re.search(pattern, line_clean, re.IGNORECASE)
                if match:
                    point = match.group(1).strip().rstrip(".")
                    key = point.lower()[:50]
                    if key not in seen and len(point) > 8:
                        seen.add(key)
                        points.append(point)
                    break
        return points[:8]
