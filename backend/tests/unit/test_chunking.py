"""Unit tests: deterministic 500/50 chunking (FR-18, AC-05)."""

from __future__ import annotations

import pytest

from app.services.chunking_service import chunk_text

SIZE = 500
OVERLAP = 50
STEP = SIZE - OVERLAP


def text_of(length: int) -> str:
    """Deterministic alphabet-repeating text of the requested length."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(alphabet[i % 26] for i in range(length))


class TestChunking:
    def test_empty_content_returns_no_chunks(self):
        assert chunk_text("") == []

    def test_short_text_single_chunk(self):
        chunks = chunk_text("hello world")
        assert chunks == ["hello world"]

    def test_exact_size_yields_single_chunk(self):
        chunks = chunk_text(text_of(SIZE), SIZE, OVERLAP)
        assert len(chunks) == 1
        assert chunks[0] == text_of(SIZE)

    def test_just_over_size_yields_two_chunks_with_overlap(self):
        source = text_of(SIZE + 1)
        chunks = chunk_text(source, SIZE, OVERLAP)
        assert len(chunks) == 2
        assert chunks[0] == source[0:SIZE]
        assert chunks[1] == source[STEP : SIZE + 1]
        # overlap correctness: last 50 chars of chunk 1 == first 50 of chunk 2
        assert chunks[0][-OVERLAP:] == chunks[1][:OVERLAP]

    def test_documented_example_950_chars(self):
        source = text_of(950)
        chunks = chunk_text(source, SIZE, OVERLAP)
        assert len(chunks) == 2
        assert chunks[0] == source[0:500]
        assert chunks[1] == source[450:950]

    def test_documented_example_long_document_offsets(self):
        source = text_of(2000)
        chunks = chunk_text(source, SIZE, OVERLAP)
        starts = [0, 450, 900, 1350, 1800]
        assert len(chunks) == len(starts)
        for chunk, start in zip(chunks, starts):
            assert chunk == source[start : start + SIZE]

    def test_all_chunks_within_size_limit(self):
        chunks = chunk_text(text_of(5000), SIZE, OVERLAP)
        assert all(len(chunk) <= SIZE for chunk in chunks)

    def test_every_chunk_is_full_size_except_the_last(self):
        chunks = chunk_text(text_of(1234), SIZE, OVERLAP)
        assert all(len(chunk) == SIZE for chunk in chunks[:-1])
        assert 0 < len(chunks[-1]) < SIZE

    def test_consecutive_overlap_is_exactly_50(self):
        source = text_of(3000)
        chunks = chunk_text(source, SIZE, OVERLAP)
        for previous, current in zip(chunks, chunks[1:]):
            assert previous[-OVERLAP:] == current[:OVERLAP]
            # and the step is exactly 450 characters
            assert len(previous) - OVERLAP == STEP

    @pytest.mark.parametrize(
        "size,overlap",
        [(0, 0), (-1, 0), (500, 500), (500, 600), (500, -5)],
    )
    def test_invalid_parameters_raise(self, size, overlap):
        with pytest.raises(ValueError):
            chunk_text("abc", size, overlap)
