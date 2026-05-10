"""
TF-IDF based search index for meeting transcript chunks.
Persists to disk using pickle for reuse across CLI invocations.
"""

import pickle
from pathlib import Path
from typing import Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.models import TranscriptChunk


class SearchIndex:
    """
    In-memory TF-IDF search index backed by scikit-learn.
    Supports saving and loading from disk so the index persists between
    CLI invocations (build once on ingest, query on search).
    """

    def __init__(self):
        """Initialize an empty search index."""
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._matrix = None  # sparse TF-IDF matrix
        self._chunks: list[TranscriptChunk] = []

    def add_chunks(self, chunks: list[TranscriptChunk]) -> None:
        """
        Add transcript chunks to the index and rebuild the TF-IDF matrix.
        Can be called multiple times; each call rebuilds from all stored chunks.

        Args:
            chunks: List of TranscriptChunk objects to add.
        """
        self._chunks.extend(chunks)
        self._rebuild()

    def _rebuild(self) -> None:
        """Rebuild the TF-IDF matrix from all stored chunks."""
        if not self._chunks:
            return
        texts = [chunk.text for chunk in self._chunks]
        self._vectorizer = TfidfVectorizer(
            max_features=10000,
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._matrix = self._vectorizer.fit_transform(texts)

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """
        Search the index for chunks most similar to the query.

        Args:
            query: Search query string.
            top_k: Maximum number of results to return.

        Returns:
            List of dicts with keys: text, meeting_id, chunk_id, chunk_index, score.
            Returns empty list if the index is empty.
        """
        if self._vectorizer is None or self._matrix is None or not self._chunks:
            return []

        query_vec = self._vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self._matrix).flatten()

        # Get top-k indices sorted by score descending
        top_indices = np.argsort(scores)[::-1][:top_k]

        results = []
        for idx in top_indices:
            score = float(scores[idx])
            if score <= 0.0:
                continue
            chunk = self._chunks[idx]
            results.append(
                {
                    "text": chunk.text,
                    "meeting_id": chunk.meeting_id,
                    "chunk_id": chunk.chunk_id,
                    "chunk_index": chunk.chunk_index,
                    "score": round(score, 4),
                }
            )

        return results

    def save(self, path: str) -> None:
        """
        Persist the index to disk using pickle.

        Args:
            path: File path to save the index to (e.g., "search_index.pkl").
        """
        data = {
            "vectorizer": self._vectorizer,
            "matrix": self._matrix,
            "chunks": [chunk.model_dump() for chunk in self._chunks],
        }
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(data, f)

    def load(self, path: str) -> None:
        """
        Load a previously saved index from disk.

        Args:
            path: Path to the saved index file.

        Raises:
            FileNotFoundError: If the index file does not exist.
        """
        if not Path(path).exists():
            raise FileNotFoundError(f"Search index not found at: {path}")

        with open(path, "rb") as f:
            data = pickle.load(f)

        self._vectorizer = data["vectorizer"]
        self._matrix = data["matrix"]
        self._chunks = [TranscriptChunk(**c) for c in data["chunks"]]

    def remove_meeting(self, meeting_id: str) -> None:
        """Remove all chunks for *meeting_id* and rebuild the index."""
        self._chunks = [c for c in self._chunks if c.meeting_id != meeting_id]
        if self._chunks:
            self._rebuild()
        else:
            self._vectorizer = None
            self._matrix = None

    @property
    def chunk_count(self) -> int:
        """Return the number of indexed chunks."""
        return len(self._chunks)
