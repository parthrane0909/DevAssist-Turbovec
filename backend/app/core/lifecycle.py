"""FastAPI lifespan management (FR-042 / FR-017).

On startup: validate config, warm the local embedding model (loaded once),
ensure the transient TurboVec store is empty. On shutdown: clear transient
in-memory state (nothing is persisted anyway).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.logging import get_logger

logger = get_logger("devassist.lifecycle")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    state = app.state.devassist
    # Eagerly load + cache the embedding model off the event loop (FR-014).
    try:
        await asyncio.to_thread(state.embedding_service.warmup)
        logger.info("Embedding model ready (dim=%s)", state.embedding_service.dimension)
    except Exception:
        logger.exception("Embedding model warm-up failed; will retry lazily on first use.")
    # Fresh, empty transient store (FR-018 / NFR-011).
    state.vector_service.clear()
    logger.info("Lifespan startup complete (vector store empty; provider=%s)", state.settings.llm_provider)
    try:
        yield
    finally:
        state.vector_service.clear()
        logger.info("Lifespan shutdown; transient vector store cleared.")
