"""Loads and parses meeting transcripts from text files."""

import re
from datetime import datetime
from pathlib import Path


def date_from_stem(stem: str) -> str:
    """
    Derive meeting date from a filename stem.

    Returns a formatted date string (e.g. "Feb 17, 2026") when the stem
    starts with exactly 8 digits in YYYYMMDD format, otherwise "Unknown".
    """
    m = re.match(r"^(\d{8})", stem)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y%m%d").strftime("%b %d, %Y")
        except ValueError:
            pass
    return "Unknown"


def extract_title_from_text(text: str) -> str:
    """Extract meeting title from explicitly labeled lines only (Title:, Subject:, etc.)."""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            for prefix in ["Meeting:", "Title:", "Subject:", "Topic:"]:
                if stripped.lower().startswith(prefix.lower()):
                    return stripped[len(prefix):].strip()
    return "Unknown Meeting"


def extract_date_from_text(text: str) -> str:
    """
    Extract meeting date from transcript text.
    Looks for patterns like 'Date:', 'Meeting Date:', YYYY-MM-DD, or Month DD, YYYY.
    """
    # Check for labeled date fields first
    labeled_patterns = [
        r"(?:Meeting\s+)?Date:\s*(.+?)(?:\n|$)",
        r"Date\s+of\s+Meeting:\s*(.+?)(?:\n|$)",
    ]
    for pattern in labeled_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            date_str = match.group(1).strip()
            # Try to parse the date value
            normalized = _normalize_date_string(date_str)
            if normalized:
                return normalized

    # Look for ISO date format
    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if iso_match:
        return iso_match.group(1)

    # Look for written date format: Month DD, YYYY or Month DD YYYY
    month_names = (
        "January|February|March|April|May|June|July|August|"
        "September|October|November|December|"
        "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
    )
    written_match = re.search(
        rf"\b({month_names})\s+(\d{{1,2}}),?\s+(\d{{4}})\b",
        text,
        re.IGNORECASE,
    )
    if written_match:
        month_str, day_str, year_str = written_match.groups()
        normalized = _parse_written_date(month_str, day_str, year_str)
        if normalized:
            return normalized

    return "Unknown"


def _normalize_date_string(date_str: str) -> str:
    """Try to normalize a date string to YYYY-MM-DD."""
    # Already ISO format
    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})$", date_str.strip())
    if iso_match:
        return iso_match.group(1)

    # Written format
    month_names = (
        "January|February|March|April|May|June|July|August|"
        "September|October|November|December|"
        "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
    )
    written_match = re.match(
        rf"^({month_names})\s+(\d{{1,2}}),?\s+(\d{{4}})$",
        date_str.strip(),
        re.IGNORECASE,
    )
    if written_match:
        month_str, day_str, year_str = written_match.groups()
        return _parse_written_date(month_str, day_str, year_str)

    return date_str  # Return as-is if we can't parse it


def _parse_written_date(month_str: str, day_str: str, year_str: str) -> str:
    """Convert month name + day + year to YYYY-MM-DD."""
    month_map = {
        "january": "01", "jan": "01",
        "february": "02", "feb": "02",
        "march": "03", "mar": "03",
        "april": "04", "apr": "04",
        "may": "05",
        "june": "06", "jun": "06",
        "july": "07", "jul": "07",
        "august": "08", "aug": "08",
        "september": "09", "sep": "09",
        "october": "10", "oct": "10",
        "november": "11", "nov": "11",
        "december": "12", "dec": "12",
    }
    month_num = month_map.get(month_str.lower())
    if month_num:
        return f"{year_str}-{month_num}-{int(day_str):02d}"
    return ""


def load_transcript(path: Path) -> str:
    """
    Load a transcript from a .txt file.

    Args:
        path: Path to the transcript file.

    Returns:
        The full text content of the transcript.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not a .txt file.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Transcript file not found: {path}")
    if path.suffix.lower() != ".txt":
        raise ValueError(f"Expected .txt file, got: {path.suffix}")
    return path.read_text(encoding="utf-8")


def load_all_transcripts(directory: Path) -> list[tuple[str, str]]:
    """
    Load all .txt transcript files from a directory.

    Args:
        directory: Path to directory containing transcript files.

    Returns:
        List of (filename, content) tuples sorted by filename.

    Raises:
        FileNotFoundError: If the directory does not exist.
    """
    directory = Path(directory)
    if not directory.exists():
        raise FileNotFoundError(f"Transcript directory not found: {directory}")
    if not directory.is_dir():
        raise ValueError(f"Expected a directory, got: {directory}")

    results = []
    for txt_file in sorted(directory.glob("*.txt")):
        content = txt_file.read_text(encoding="utf-8")
        results.append((txt_file.name, content))

    return results
