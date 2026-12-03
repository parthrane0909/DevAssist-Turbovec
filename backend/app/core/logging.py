"""Logging setup with secret redaction.

Credentials (e.g. Groq API keys) are never written to logs: any token-looking
substring is replaced before a record is emitted.
"""

from __future__ import annotations

import logging
import re

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

_PATTERNS = [
    # Groq API keys look like gsk_...
    re.compile(r"gsk_[A-Za-z0-9_\-]{8,}"),
    # Generic "api_key=..." / "token: ..." assignments in messages.
    re.compile(r"(?i)\b(api[_-]?key|authorization|bearer|token)\b(\s*[=:]\s*)\S+"),
]


def redact(text: str) -> str:
    """Return `text` with anything credential-like replaced."""
    redacted = _PATTERNS[0].sub("[REDACTED]", text)
    redacted = _PATTERNS[1].sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", redacted)
    return redacted


class RedactionFilter(logging.Filter):
    """Rewrites every record's message through :func:`redact`."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - defensive
            return True
        record.msg = redact(message)
        record.args = ()
        return True


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logging exactly once (safe to call repeatedly)."""
    root = logging.getLogger()
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        logging.basicConfig(level=level, format=LOG_FORMAT)
    root.setLevel(level)
    for handler in root.handlers:
        if not any(isinstance(f, RedactionFilter) for f in handler.filters):
            handler.addFilter(RedactionFilter())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
