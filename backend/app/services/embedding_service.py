"""Local embedding generation (sentence-transformers, no paid APIs).

The model is loaded lazily exactly once per process (module-level cache) and
reused for document chunks and user queries — never reloaded per request.

All vectors are L2-normalized for cosine-equivalent TurboVec search.
"""

from __future__ import annotations

import threading

import numpy as np

from app.core.exceptions import EmbeddingError

DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Mandatory embedding dimension for all-MiniLM-L6-v2 (FR-011); vector store dim.
EXPECTED_DIMENSION = 384

# One SentenceTransformer per model name for the lifetime of the process.
_MODEL_CACHE: dict[str, object] = {}
_CACHE_LOCK = threading.Lock()


def _model_dimension(model) -> int:
    """Dimension accessor compatible with old and new sentence-transformers."""
    getter = getattr(model, "get_embedding_dimension", None)
    if getter is None:  # sentence-transformers < 5.x
        getter = model.get_sentence_embedding_dimension
    return int(getter())


class EmbeddingService:
    """Embeds documents and queries with a shared, cached model instance."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self._expected_dimension: int | None = None

    @property
    def dimension(self) -> int | None:
        """Embedding dimension once the model has been initialized."""
        return self._expected_dimension

    # --- model lifecycle --------------------------------------------------
    def _get_model(self):
        with _CACHE_LOCK:
            cached = _MODEL_CACHE.get(self.model_name)
            if cached is not None:
                return cached
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(self.model_name)
            except Exception as exc:
                raise EmbeddingError(
                    f"The embedding model '{self.model_name}' failed to initialize."
                ) from exc
            dimension = _model_dimension(model)
            if not dimension or dimension <= 0:
                raise EmbeddingError("The embedding model reported an invalid dimension.")
            _MODEL_CACHE[self.model_name] = model
            return model

    def warmup(self) -> int:
        """Eagerly load + cache the model; return embedding dimension (FR-014)."""
        model = self._get_model()
        dimension = _model_dimension(model)
        self._expected_dimension = dimension
        return dimension

    # --- encoding ---------------------------------------------------------
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an ``(n, dim)`` float32 matrix of normalized embeddings."""
        if not texts:
            raise EmbeddingError("No texts provided for embedding.")
        model = self._get_model()
        try:
            raw = model.encode(
                list(texts),
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            raise EmbeddingError("Embedding generation failed.") from exc

        vectors = np.asarray(raw, dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[0] != len(texts):
            raise EmbeddingError("Embedding generation produced an unexpected shape.")
        dimension = int(vectors.shape[1])
        if dimension <= 0:
            raise EmbeddingError("Embedding generation produced zero-length vectors.")
        if dimension != EXPECTED_DIMENSION:
            raise EmbeddingError(
                f"Embedding dimension {dimension} != required {EXPECTED_DIMENSION}."
            )
        if vectors.dtype != np.float32:
            raise EmbeddingError("Embeddings must be float32.")
        if not np.isfinite(vectors).all():
            raise EmbeddingError("Embeddings contain NaN or infinite values.")
        if self._expected_dimension is None:
            self._expected_dimension = dimension
        elif dimension != self._expected_dimension:
            raise EmbeddingError("Embedding dimension changed unexpectedly.")
        return vectors

    def embed_query(self, text: str) -> np.ndarray:
        """Embed a single user query with the same model as documents."""
        return self.embed([text])[0]

    @staticmethod
    def is_normalized(vectors: np.ndarray, atol: float = 1e-3) -> bool:
        """Utility used by tests: all rows are unit-length."""
        norms = np.linalg.norm(vectors, axis=1)
        return bool(np.allclose(norms, 1.0, atol=atol))
