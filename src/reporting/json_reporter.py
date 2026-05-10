"""JSON report generator for machine-readable output."""

import json
from datetime import datetime, timezone
from src.models import MeetingRecord


class JsonReporter:
    """Generates JSON-formatted reports from meeting summary data."""

    def generate(self, record: MeetingRecord) -> str:
        data = record.model_dump()
        data["report_generated_at"] = datetime.now(timezone.utc).isoformat() + "Z"
        return json.dumps(data, indent=2, ensure_ascii=False)
