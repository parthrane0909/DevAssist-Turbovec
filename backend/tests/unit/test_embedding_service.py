"""Unit tests: local embeddings (FR-30..FR-32, AC-06).

Uses the real sentence-transformers model (local, free, cached) to verify
dimensions, normalization, consistency and model reuse.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.core.exceptions import EmbeddingError
from app.services.embedding_service import DEFAULT_MODEL_NAME, EmbeddingService

EXPECTED_DIMENSION = 384


@pytest.fixture(scope="module")
def service() -> EmbeddingService:
    return EmbeddingService()


class TestDimensions:
    def test_document_embedding_dimension(self, service: EmbeddingService):
        vectors = service.embed(["fastapi streaming websockets"])
        assert vectors.shape == (1, EXPECTED_DIMENSION)
        assert vectors.dtype == np.float32

    def test_batch_embedding_shape(self, service: EmbeddingService):
        vectors = service.embed(["alpha", "beta", "gamma"])
        assert vectors.shape == (3, EXPECTED_DIMENSION)

    def test_dimension_reported_after_first_use(self, service: EmbeddingService):
        service.embed(["warm up"])
        assert service.dimension == EXPECTED_DIMENSION


class TestNormalization:
    def test_vectors_are_unit_length(self, service: EmbeddingService):
        vectors = service.embed(["normalize me", "and me too"])
        assert service.is_normalized(vectors)

    def test_query_vector_is_normalized(self, service: EmbeddingService):
        query = service.embed_query("how do i sort a list?")
        assert np.isclose(np.linalg.norm(query), 1.0, atol=1e-3)


class TestConsistency:
    def test_identical_input_produces_identical_vector(self, service: EmbeddingService):
        first = service.embed_query("same text")
        second = service.embed_query("same text")
        assert np.allclose(first, second)

    def test_query_and_document_paths_agree(self, service: EmbeddingService):
        query = service.embed_query("identical content")
        document = service.embed(["identical content"])
        assert np.allclose(query, document[0])

    def test_different_inputs_produce_different_vectors(self, service: EmbeddingService):
        a = service.embed_query("async python coroutines")
        b = service.embed_query("css flexbox alignment")
        assert not np.allclose(a, b)


class TestModelReuse:
    def test_model_is_loaded_once_per_process(self, service: EmbeddingService):
        first = service._get_model()
        second = service._get_model()
        assert first is second

    def test_separate_service_instances_share_the_cached_model(self):
        other = EmbeddingService(DEFAULT_MODEL_NAME)
        assert other._get_model() is EmbeddingService()._get_model()


class TestErrors:
    def test_empty_input_raises(self, service: EmbeddingService):
        with pytest.raises(EmbeddingError):
            service.embed([])
