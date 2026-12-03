"""Token estimation utilities.

The exact tokenizer of a hosted Groq model is not reliably available offline,
so budget math uses a documented, conservative character-based estimator:

    estimated_tokens ≈ ceil(len(text) / 4)

(~4 characters per token is a common average for English *and* code on modern
BPE tokenizers; the constant lives here so it can be swapped for a real
tokenizer without touching prompt construction elsewhere.)
"""

from __future__ import annotations

import math

CHARS_PER_TOKEN = 4
# Chat templates add framing tokens (role markers, separators) per message.
MESSAGE_TOKEN_OVERHEAD = 4


def estimate_tokens(text: str) -> int:
    """Conservative token estimate for a string (0 for empty input)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


def estimate_message_tokens(content: str) -> int:
    """Estimated tokens for one chat message including its framing overhead."""
    return estimate_tokens(content) + MESSAGE_TOKEN_OVERHEAD


def estimate_messages_tokens(messages: list[dict]) -> int:
    """Total estimated tokens for a list of ``{"role", "content"}`` messages."""
    return sum(estimate_message_tokens(str(m.get("content", ""))) for m in messages)
