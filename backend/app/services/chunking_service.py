"""Deterministic character-based chunking.

Documented parameters (must not change):
    chunk size  = 500 characters
    overlap     = 50 characters   (step = 450)

Example for a long document::

    Chunk 1 → chars [0, 500)
    Chunk 2 → chars [450, 950)
    Chunk 3 → chars [900, 1400)

The final chunk may be shorter than ``chunk_size``.
"""

from __future__ import annotations


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split ``text`` into overlapping character windows.

    Empty input returns ``[]``; callers decide whether an empty document is an
    error (extraction rejects empty documents before chunking).
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and smaller than chunk_size.")
    if not text:
        return []

    step = chunk_size - overlap
    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = start + chunk_size
        chunks.append(text[start:end])
        if end >= length:
            break
        start += step
    return chunks
