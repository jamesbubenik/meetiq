"""Tests for the text chunking module."""

import pytest
from src.chunking import chunk_text


class TestChunkText:
    def test_empty_string_returns_empty_list(self):
        """Empty input should return empty list."""
        assert chunk_text("") == []

    def test_whitespace_only_returns_empty_list(self):
        """Whitespace-only input should return empty list."""
        assert chunk_text("   \n\t  ") == []

    def test_short_text_returns_single_chunk(self):
        """Text shorter than chunk_size should return exactly one chunk."""
        text = "This is a short sentence."
        result = chunk_text(text, chunk_size=100)
        assert len(result) == 1
        assert result[0] == text

    def test_exact_chunk_size_returns_single_chunk(self):
        """Text with exactly chunk_size words should return one chunk."""
        words = " ".join(f"word{i}" for i in range(10))
        result = chunk_text(words, chunk_size=10)
        assert len(result) == 1

    def test_longer_text_produces_multiple_chunks(self):
        """Text much longer than chunk_size should produce multiple chunks."""
        text = " ".join(["word"] * 1000)
        result = chunk_text(text, chunk_size=100, overlap=10)
        assert len(result) > 1

    def test_each_chunk_respects_size_limit(self):
        """No chunk should exceed chunk_size words."""
        text = " ".join(f"w{i}" for i in range(500))
        chunk_size = 50
        result = chunk_text(text, chunk_size=chunk_size, overlap=5)
        for chunk in result:
            assert len(chunk.split()) <= chunk_size

    def test_overlap_creates_repeated_words(self):
        """With overlap, end of chunk N should match start of chunk N+1."""
        words = [f"w{i}" for i in range(30)]
        text = " ".join(words)
        result = chunk_text(text, chunk_size=10, overlap=3)
        assert len(result) >= 2
        # Last 3 words of chunk 0 should appear at start of chunk 1
        chunk0_words = result[0].split()
        chunk1_words = result[1].split()
        overlap_words = chunk0_words[-3:]
        assert chunk1_words[:3] == overlap_words

    def test_zero_overlap_works(self):
        """Overlap of 0 should work without errors."""
        text = " ".join(f"w{i}" for i in range(100))
        result = chunk_text(text, chunk_size=20, overlap=0)
        assert len(result) == 5
        for chunk in result:
            assert len(chunk.split()) == 20

    def test_overlap_larger_than_chunk_size_defaults_to_zero(self):
        """When overlap >= chunk_size, should behave as if overlap=0."""
        text = " ".join(f"w{i}" for i in range(50))
        # Should not crash
        result = chunk_text(text, chunk_size=10, overlap=10)
        assert len(result) > 0
        for chunk in result:
            assert len(chunk.split()) <= 10

    def test_chunks_cover_all_words(self):
        """All unique words from the original text should appear in at least one chunk."""
        words = [f"unique{i}" for i in range(100)]
        text = " ".join(words)
        result = chunk_text(text, chunk_size=20, overlap=5)
        all_chunk_words = set(" ".join(result).split())
        for word in words:
            assert word in all_chunk_words

    def test_single_word_text(self):
        """Single word input should return one chunk with that word."""
        result = chunk_text("hello", chunk_size=500)
        assert result == ["hello"]

    def test_real_transcript_chunking(self):
        """Should chunk a realistic transcript into multiple pieces."""
        transcript = """
        Sarah [PM]: Good morning everyone. Today we're reviewing the release.
        Marcus [Eng]: Engineering looks good. We have 3 open defects.
        Priya [QA]: QA regression is 94% complete. Two suites are blocked.
        Devon [DevOps]: The staging environment will be fixed by end of day.
        Sarah [PM]: Excellent. Let's confirm the go/no-go decision.
        """ * 10  # Make it longer
        result = chunk_text(transcript, chunk_size=50, overlap=10)
        assert len(result) > 1
