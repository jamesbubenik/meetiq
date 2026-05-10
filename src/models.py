"""Pydantic v2 data models for the meeting intelligence pipeline."""

from pydantic import BaseModel, Field


class MeetingRecord(BaseModel):
    """Summary of a single meeting, derived from its transcript."""
    meeting_title: str = Field(description="Title or subject of the meeting")
    meeting_date: str = Field(default="Unknown", description="Date of the meeting")
    source_file: str = Field(description="Path to the source file")
    summary: str = Field(description="2-3 sentence summary of the meeting")
    key_points: list[str] = Field(default_factory=list, description="Key points from the meeting")


class MeetingMetadata(BaseModel):
    """Lightweight index record stored in the database."""
    meeting_id: str = Field(description="Deterministic ID derived from filename stem")
    title: str = Field(description="Meeting title")
    source_file: str = Field(description="Path to the source file")
    date: str = Field(description="Meeting date")
    ingested_at: str = Field(description="Timestamp when the meeting was stored")


class TranscriptChunk(BaseModel):
    """A chunk of transcript text for search indexing."""
    chunk_id: str = Field(description="Unique identifier for this chunk")
    meeting_id: str = Field(description="ID of the meeting this chunk belongs to")
    text: str = Field(description="The text content of this chunk")
    chunk_index: int = Field(description="Sequential index of this chunk within the meeting")
