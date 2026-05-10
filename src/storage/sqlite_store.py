"""SQLite storage backend for meeting metadata and summary records."""

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Optional

from src.models import MeetingMetadata, MeetingRecord


class SQLiteStore:
    """
    Persistent storage for meeting metadata and summaries.
    Database is created automatically if it does not exist.
    """

    def __init__(self, db_path: str = "meetiq.db"):
        self.db_path = str(db_path)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS meeting_metadata (
                    meeting_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    source_file TEXT NOT NULL,
                    date TEXT NOT NULL,
                    ingested_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS meeting_records (
                    meeting_id TEXT PRIMARY KEY,
                    source_file TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

    def save_meeting_metadata(self, metadata: MeetingMetadata) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO meeting_metadata
                    (meeting_id, title, source_file, date, ingested_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    metadata.meeting_id,
                    metadata.title,
                    metadata.source_file,
                    metadata.date,
                    metadata.ingested_at,
                ),
            )
            conn.commit()

    def save_record(self, record: MeetingRecord) -> None:
        meeting_id = self._make_meeting_id(record.source_file)
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO meeting_records
                    (meeting_id, source_file, record_json)
                VALUES (?, ?, ?)
                """,
                (meeting_id, record.source_file, record.model_dump_json()),
            )
            conn.commit()

    def get_all_meetings(self) -> list[MeetingMetadata]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM meeting_metadata ORDER BY ingested_at DESC"
            ).fetchall()
        return [
            MeetingMetadata(
                meeting_id=row["meeting_id"],
                title=row["title"],
                source_file=row["source_file"],
                date=row["date"],
                ingested_at=row["ingested_at"],
            )
            for row in rows
        ]

    def get_record(self, meeting_id: str) -> Optional[MeetingRecord]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT record_json FROM meeting_records WHERE meeting_id = ?",
                (meeting_id,),
            ).fetchone()
        if row is None:
            return None
        return MeetingRecord.model_validate_json(row["record_json"])

    def get_record_by_stem(self, stem: str) -> Optional[MeetingRecord]:
        """Look up a meeting record by filename stem (without extension)."""
        meeting_id = self._make_meeting_id(stem)
        return self.get_record(meeting_id)

    def get_all_records(self) -> list[MeetingRecord]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT record_json FROM meeting_records ORDER BY created_at DESC"
            ).fetchall()
        return [MeetingRecord.model_validate_json(row["record_json"]) for row in rows]

    def delete_meeting(self, meeting_id: str) -> None:
        """Delete all stored data for a meeting from both tables."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM meeting_records  WHERE meeting_id = ?", (meeting_id,))
            conn.execute("DELETE FROM meeting_metadata WHERE meeting_id = ?", (meeting_id,))
            conn.commit()

    @staticmethod
    def _make_meeting_id(source_file: str) -> str:
        name = Path(source_file).stem
        return hashlib.md5(name.encode()).hexdigest()[:12]
