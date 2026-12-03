"""In-memory **TurboVec** vector storage (replaces FAISS).

Engine: ``turbovec.IdMapIndex`` with ``dim=384`` and ``bit_width=4`` (4-bit
quantization). Vectors are L2-normalized embeddings of
``sentence-transformers/all-MiniLM-L6-v2``; ranking preserves cosine semantics
with 4-bit recall measured against a float32 reference (see docs).

Storage model (FR-020 — *not* the upgrade-guide rebuild defect):

* an **authoritative in-memory collection** of every accepted vector + ID +
  metadata is kept per session;
* a live TurboVec index is derived from it;
* mutations are protected by a re-entrant lock; readers hold the same lock;
* index construction happens on a **local** instance first and is then
  **atomically swapped** in — searches never observe a partially built index;
* ``rebuild_index()`` rebuilds from the **complete** collection, never from
  only pending embeddings;
* incremental insertion uses TurboVec ``add_with_ids`` only because IDs are
  unique, monotonic ``uint64`` and vectors are validated; on any failure the
  index is restored from the authoritative collection;
* **no persistence** — everything is in process memory; restart => empty.

Metadata per chunk (FR-019, minimum): ``chunk_id``, ``document_id``, ``text``,
``filename``, ``chunk_index``; ``vector_id`` resolves reliably to metadata.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np
from turbovec import IdMapIndex

from app.core.exceptions import VectorStoreError
from app.models.chunk import VectorRecord

# TurboVec configuration (mandatory; not silently changed).
VECTOR_DIMENSION = 384
BIT_WIDTH = 4

# Per-session name for the session-less / original contract.
DEFAULT_SESSION_ID = "default"


@dataclass
class _Entry:
    """Authoritative vector + metadata for one indexed chunk."""

    vector: np.ndarray  # float32, shape (VECTOR_DIMENSION,)
    record: VectorRecord


@dataclass
class _SessionIndex:
    """One session's authoritative collection + derived TurboVec index."""

    dimension: int
    index: IdMapIndex
    entries: dict[int, _Entry] = field(default_factory=dict)
    next_vector_id: int = 0


def _empty_index(dimension: int) -> IdMapIndex:
    return IdMapIndex(dim=dimension, bit_width=BIT_WIDTH)


def _build_index(dimension: int, entries: dict[int, _Entry]) -> IdMapIndex:
    """Construct a **fresh** TurboVec index from the complete collection.

    Built on a local instance; caller swaps it in atomically. Never rebuilds
    from only pending/new embeddings.
    """
    index = _empty_index(dimension)
    if entries:
        ordered_ids = sorted(entries.keys())
        ids = np.asarray(ordered_ids, dtype=np.uint64)
        matrix = np.ascontiguousarray(
            np.stack([entries[vector_id].vector for vector_id in ordered_ids]),
            dtype=np.float32,
        )
        index.add_with_ids(matrix, ids)
    return index


def _validate_vector_array(vectors: np.ndarray, dimension: int, *, count: int | None) -> np.ndarray:
    """Coerce to a contiguous float32 ``(n, dimension)`` matrix; reject bad input."""
    array = np.asarray(vectors, dtype=np.float32)
    if array.ndim != 2:
        raise VectorStoreError("Vectors must form a 2-D array.")
    if count is not None and array.shape[0] != count:
        raise VectorStoreError("Vector/metadata count mismatch.")
    if array.shape[1] != dimension:
        raise VectorStoreError(
            f"Embedding dimension {array.shape[1]} does not match index dimension {dimension}."
        )
    if not np.isfinite(array).all():
        raise VectorStoreError("Vectors must not contain NaN or infinite values.")
    return np.ascontiguousarray(array, dtype=np.float32)


def _validate_query(query_vector: np.ndarray, dimension: int) -> np.ndarray:
    """Validate a single query vector; return contiguous float32 ``(1, dimension)``."""
    array = np.asarray(query_vector, dtype=np.float32).reshape(-1)
    if array.shape[0] != dimension:
        raise VectorStoreError(
            f"Query embedding dimension {array.shape[0]} does not match index dimension {dimension}."
        )
    if not np.isfinite(array).all():
        raise VectorStoreError("Query vector must not contain NaN or infinite values.")
    return np.ascontiguousarray(array.reshape(1, dimension), dtype=np.float32)


class VectorRepository:
    """Store, search, evict, clear and rebuild normalized vectors per session."""

    def __init__(self, dimension: int = VECTOR_DIMENSION, bit_width: int = BIT_WIDTH) -> None:
        self.dimension = dimension
        self.bit_width = bit_width
        self._sessions: dict[str, _SessionIndex] = {}
        # Reentrant: reads share the lock with writes; rebuild happens under
        # the same lock; RLock keeps internal helpers composable. CPU-heavy
        # callers offload to worker threads (FR-040/41).
        self._lock = threading.RLock()

    # --- session helpers --------------------------------------------------
    def _session_key(self, session_id: str | None) -> str:
        return session_id or DEFAULT_SESSION_ID

    def _get_or_create(self, session_id: str) -> _SessionIndex:
        existing = self._sessions.get(session_id)
        if existing is not None:
            return existing
        created = _SessionIndex(
            dimension=self.dimension, index=_empty_index(self.dimension)
        )
        self._sessions[session_id] = created
        return created

    # --- writes -----------------------------------------------------------
    def add(self, session_id: str, vectors: np.ndarray, records: list[VectorRecord]) -> None:
        """Add validated normalized vectors + metadata (FR-019/FR-024).

        Vector IDs are assigned as unique monotonic ``uint64`` per session and
        set on each record (``record.vector_id``). Insertion is atomic w.r.t.
        readers; on any failure the live index is restored from the
        authoritative collection.
        """
        key = self._session_key(session_id)
        if len(records) == 0:
            return
        array = _validate_vector_array(vectors, self.dimension, count=len(records))
        with self._lock:
            session_index = self._get_or_create(key)
            new_ids: list[int] = []
            staged: dict[int, _Entry] = {}
            next_id = session_index.next_vector_id
            for row, record in zip(array, records):
                vector_id = next_id
                next_id += 1
                record.vector_id = vector_id
                staged[vector_id] = _Entry(vector=row.copy(), record=record)
                new_ids.append(vector_id)
            try:
                session_index.index.add_with_ids(
                    array, np.asarray(new_ids, dtype=np.uint64)
                )
            except Exception as exc:
                # roll back: rebuild from untouched authoritative collection
                session_index.index = _build_index(session_index.dimension, session_index.entries)
                raise VectorStoreError("Failed to add vectors to the TurboVec index.") from exc
            session_index.entries.update(staged)
            session_index.next_vector_id = next_id

    def remove_document(self, session_id: str, document_id: str) -> int:
        """Drop every vector for a document; atomic full rebuild; returns count removed."""
        key = self._session_key(session_id)
        with self._lock:
            session_index = self._sessions.get(key)
            if session_index is None:
                return 0
            kept = {
                vector_id: entry
                for vector_id, entry in session_index.entries.items()
                if entry.record.document_id != document_id
            }
            removed = len(session_index.entries) - len(kept)
            if removed == 0:
                return 0
            rebuilt = _build_index(session_index.dimension, kept)  # local; atomic swap
            session_index.entries = kept
            session_index.index = rebuilt
            return removed

    def clear_session(self, session_id: str) -> None:
        """Clear one session's vectors + metadata."""
        key = self._session_key(session_id)
        with self._lock:
            self._sessions.pop(key, None)

    def clear(self) -> None:
        """Clear the entire store (all sessions). FR-023."""
        with self._lock:
            self._sessions.clear()

    def rebuild_index(self, session_id: str | None = None) -> int:
        """Rebuild from the **complete** authoritative collection; atomic swap.

        Builds a fresh TurboVec index on a local instance and only then
        replaces the active one. Returns number of vectors indexed. Safe under
        concurrency (lock); never exposes partially constructed state.
        """
        with self._lock:
            targets = (
                [self._session_key(session_id)]
                if session_id is not None
                else list(self._sessions.keys())
            )
            total = 0
            for key in targets:
                session_index = self._sessions.get(key)
                if session_index is None:
                    continue
                rebuilt = _build_index(session_index.dimension, session_index.entries)
                session_index.index = rebuilt  # atomic swap after success
                total += len(session_index.entries)
            return total

    # --- reads ------------------------------------------------------------
    def search(
        self,
        session_id: str,
        query_vector: np.ndarray,
        top_k: int,
        filename: str | None = None,
    ) -> list[tuple[VectorRecord, float]]:
        """Top-``top_k`` ``(record, score)`` best-first (FR-021).

        ``filename`` (optional) restricts results to an **exact** filename match
        (FR-010); unrelated documents never appear. ``top_k<=0`` -> ``[]``;
        fewer results if fewer eligible; empty index/allowlist -> ``[]``.
        Reads hold the lock; never observe partial rebuild state.
        """
        if top_k <= 0:
            return []
        key = self._session_key(session_id)
        query = _validate_query(query_vector, self.dimension)
        with self._lock:
            session_index = self._sessions.get(key)
            if session_index is None or not session_index.entries:
                return []
            entries = session_index.entries
            if filename is not None:
                allowlist_ids = sorted(
                    vector_id
                    for vector_id, entry in entries.items()
                    if entry.record.filename == filename
                )
                if not allowlist_ids:
                    return []
                effective_k = min(top_k, len(allowlist_ids))
                allowlist = np.asarray(allowlist_ids, dtype=np.uint64)
                scores, ids = session_index.index.search(query, effective_k, allowlist=allowlist)
            else:
                effective_k = min(top_k, len(entries))
                scores, ids = session_index.index.search(query, effective_k)
            results: list[tuple[VectorRecord, float]] = []
            for score, vector_id in zip(scores[0].tolist(), ids[0].tolist()):
                entry = entries.get(int(vector_id))
                if entry is None:  # stale id — skip defensively
                    continue
                results.append((entry.record, float(score)))
            return results

    def get_file_list(self, session_id: str | None = None) -> list[dict]:
        """Indexed documents/files for a session (or all sessions) — FR-023."""
        with self._lock:
            keys = [self._session_key(session_id)] if session_id is not None else list(self._sessions)
            files: list[dict] = []
            for key in keys:
                session_index = self._sessions.get(key)
                if session_index is None:
                    continue
                per_doc: dict[str, dict] = {}
                for entry in session_index.entries.values():
                    record = entry.record
                    item = per_doc.setdefault(
                        record.document_id,
                        {
                            "document_id": record.document_id,
                            "filename": record.filename,
                            "session_id": key,
                            "chunks": 0,
                        },
                    )
                    item["chunks"] += 1
                files.extend(per_doc.values())
            return files

    def count(self, session_id: str) -> int:
        key = self._session_key(session_id)
        with self._lock:
            session_index = self._sessions.get(key)
            return 0 if session_index is None else len(session_index.entries)

    def has_session(self, session_id: str) -> bool:
        return self.count(session_id) > 0

    def get_record(self, session_id: str, vector_id: int) -> VectorRecord | None:
        """Resolve a vector id to its metadata (reliable mapping, FR-019/24)."""
        key = self._session_key(session_id)
        with self._lock:
            session_index = self._sessions.get(key)
            if session_index is None:
                return None
            entry = session_index.entries.get(int(vector_id))
            return entry.record if entry else None
