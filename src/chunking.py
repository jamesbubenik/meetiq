"""Text chunking utilities for building the search index."""


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """
    Split text into overlapping chunks by word count.

    Args:
        text: The text to chunk.
        chunk_size: Maximum number of words per chunk.
        overlap: Number of words to overlap between consecutive chunks.

    Returns:
        List of text chunks. Returns empty list for empty input.

    Notes:
        - If text has fewer words than chunk_size, returns a single chunk.
        - Overlap must be less than chunk_size; if not, overlap is set to 0.
        - Each chunk is joined by spaces from the original word tokens.
    """
    if not text or not text.strip():
        return []

    # Safety: ensure overlap is valid
    if overlap >= chunk_size:
        overlap = 0

    words = text.split()

    if len(words) <= chunk_size:
        return [" ".join(words)]

    chunks = []
    step = chunk_size - overlap
    start = 0

    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunk_words = words[start:end]
        chunks.append(" ".join(chunk_words))

        if end == len(words):
            break

        start += step

    return chunks
