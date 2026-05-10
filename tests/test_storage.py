"""Tests for the SQLite storage backend."""

import pytest
from datetime import datetime, timezone
from src.models import MeetingMetadata, MeetingRecord
from src.storage.sqlite_store import SQLiteStore


def make_metadata(meeting_id: str = "test_001", title: str = "Test Meeting") -> MeetingMetadata:
    return MeetingMetadata(
        meeting_id=meeting_id,
        title=title,
        source_file=f"{meeting_id}.txt",
        date="2026-04-28",
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )


def make_record(source_file: str = "test_meeting.txt") -> MeetingRecord:
    return MeetingRecord(
        meeting_title="Test Meeting",
        meeting_date="2026-04-28",
        source_file=source_file,
        summary="This was a productive meeting about testing the pipeline.",
        key_points=["Decided to proceed with the release", "Agreed on testing strategy"],
    )


@pytest.fixture
def db_store(tmp_path):
    return SQLiteStore(db_path=str(tmp_path / "test.db"))


class TestSQLiteStoreInit:
    def test_creates_database_file(self, tmp_path):
        import os
        db_path = str(tmp_path / "new_db.db")
        SQLiteStore(db_path=db_path)
        assert os.path.exists(db_path)

    def test_can_create_in_existing_path(self, tmp_path):
        assert SQLiteStore(db_path=str(tmp_path / "test.db")) is not None


class TestSaveMeetingMetadata:
    def test_saves_metadata(self, db_store):
        db_store.save_meeting_metadata(make_metadata())
        assert len(db_store.get_all_meetings()) == 1

    def test_retrieves_correct_fields(self, db_store):
        db_store.save_meeting_metadata(make_metadata(meeting_id="abc123", title="My Test Meeting"))
        result = db_store.get_all_meetings()[0]
        assert result.meeting_id == "abc123"
        assert result.title == "My Test Meeting"
        assert result.date == "2026-04-28"

    def test_upsert_on_duplicate_id(self, db_store):
        db_store.save_meeting_metadata(make_metadata(meeting_id="dup", title="Original"))
        db_store.save_meeting_metadata(make_metadata(meeting_id="dup", title="Updated"))
        results = db_store.get_all_meetings()
        assert len(results) == 1
        assert results[0].title == "Updated"

    def test_multiple_meetings_stored(self, db_store):
        for i in range(5):
            db_store.save_meeting_metadata(make_metadata(meeting_id=f"m{i}"))
        assert len(db_store.get_all_meetings()) == 5


class TestSaveAndGetRecord:
    def test_saves_record(self, db_store):
        db_store.save_record(make_record())

    def test_retrieves_record_by_id(self, db_store):
        record = make_record(source_file="test_meeting.txt")
        db_store.save_record(record)
        meeting_id = SQLiteStore._make_meeting_id("test_meeting.txt")
        retrieved = db_store.get_record(meeting_id)
        assert retrieved is not None
        assert retrieved.meeting_title == "Test Meeting"
        assert retrieved.meeting_date == "2026-04-28"

    def test_retrieves_record_by_stem(self, db_store):
        db_store.save_record(make_record(source_file="standup.txt"))
        retrieved = db_store.get_record_by_stem("standup")
        assert retrieved is not None
        assert retrieved.meeting_title == "Test Meeting"

    def test_get_nonexistent_returns_none(self, db_store):
        assert db_store.get_record("nonexistent_xyz") is None

    def test_record_preserves_key_points(self, db_store):
        db_store.save_record(make_record())
        meeting_id = SQLiteStore._make_meeting_id("test_meeting.txt")
        retrieved = db_store.get_record(meeting_id)
        assert len(retrieved.key_points) == 2
        assert retrieved.key_points[0] == "Decided to proceed with the release"

    def test_get_all_records(self, db_store):
        for i in range(3):
            db_store.save_record(make_record(source_file=f"meeting_{i}.txt"))
        assert len(db_store.get_all_records()) == 3

    def test_upsert_on_duplicate_source(self, db_store):
        r1 = make_record(source_file="same.txt")
        r1 = r1.model_copy(update={"meeting_title": "First Title"})
        r2 = make_record(source_file="same.txt")
        r2 = r2.model_copy(update={"meeting_title": "Updated Title"})
        db_store.save_record(r1)
        db_store.save_record(r2)
        all_records = db_store.get_all_records()
        assert len(all_records) == 1
        assert all_records[0].meeting_title == "Updated Title"
