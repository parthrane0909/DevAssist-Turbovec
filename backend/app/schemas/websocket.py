"""WebSocket event payloads.

The documented event shapes are preserved exactly:

* token:   ``{"token": "...", "status": "streaming"}``
* done:    ``{"status": "done"}``

Additive events (documented as recommended fills):

* started: ``{"status": "started"}``
* error:   ``{"status": "error", "message": "..."}``
"""

from __future__ import annotations

from pydantic import BaseModel


class TokenEvent(BaseModel):
    token: str
    status: str = "streaming"


class StatusEvent(BaseModel):
    status: str
    message: str | None = None
    # Spec error shape {"error": msg}; `message` retained for compatibility.
    error: str | None = None


def started_event() -> dict:
    return StatusEvent(status="started").model_dump(exclude_none=True)


def token_event(token: str) -> dict:
    return TokenEvent(token=token).model_dump()


def done_event() -> dict:
    return StatusEvent(status="done").model_dump(exclude_none=True)


def error_event(message: str) -> dict:
    # GAP-004: emit BOTH `error` (documented) and `message` + status (retained).
    return StatusEvent(status="error", message=message, error=message).model_dump(exclude_none=True)


class RetrievedSource(BaseModel):
    """A retrieved document excerpt. User's own content; no secrets."""

    filename: str
    chunk_index: int
    excerpt: str
    score: float


class SourcesEvent(BaseModel):
    """Additive event emitted after retrieval, before streaming (no protocol break).

    `grounded` = at least one source was retrieved; absence ⇒ not document-grounded.
    """

    status: str = "sources"
    sources: list[RetrievedSource]
    grounded: bool


def sources_event(sources: list[dict]) -> dict:
    parsed = [RetrievedSource(**s) for s in sources]
    return SourcesEvent(sources=parsed, grounded=bool(parsed)).model_dump()
