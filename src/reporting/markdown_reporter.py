"""Markdown report generator for meeting summaries."""

from datetime import datetime, timezone
from src.models import MeetingRecord


class MarkdownReporter:
    """Generates human-readable Markdown reports from meeting summary data."""

    def generate(self, record: MeetingRecord) -> str:
        lines = [
            record.summary,
            "",
        ]

        if record.key_points:
            lines += ["## Key Points", ""]
            for point in record.key_points:
                lines.append(f"- {point}")
            lines.append("")

        lines.append("---")
        lines.append(
            f"_Report generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}_"
        )

        return "\n".join(lines)
