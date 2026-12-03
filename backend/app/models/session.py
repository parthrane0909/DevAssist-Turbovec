"""Session entity."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class ChatSession:
    """A transient, in-memory chat session (no persistence by design)."""

    session_id: str = field(default_factory=new_uuid)
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class ChatMessage:
    """A single message belonging to a session's in-memory history."""

    message_id: str = field(default_factory=new_uuid)
    session_id: str = ""
    role: str = "user"  # "user" | "assistant"
    content: str = ""
    timestamp: datetime = field(default_factory=utcnow)
