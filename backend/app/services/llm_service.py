"""LLM provider abstraction.

Two explicitly configured providers (selected by ``LLM_PROVIDER``):

* ``groq`` — live streaming via the Groq Python SDK (async client).
* ``mock`` — deterministic canned streaming for development and tests.

When the provider is ``groq`` the service NEVER falls back to mock: missing or
invalid credentials raise :class:`ConfigurationError` at startup.

Provider-specific code stays here — retrieval, prompt building and the
WebSocket layer only see the generic ``stream()`` interface.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import AsyncIterator
from typing import Protocol

import groq
from groq import AsyncGroq

from app.core.config import GROQ_PROVIDER, MOCK_PROVIDER, Settings
from app.core.exceptions import (
    ConfigurationError,
    LLMAuthenticationError,
    LLMError,
    LLMInvalidRequestError,
    LLMNetworkError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)

DEFAULT_TIMEOUT_SECONDS = 60.0
MAX_RETRY_DELAY_SECONDS = 10.0

logger = logging.getLogger("devassist.llm")

PROVIDER_NAME = GROQ_PROVIDER


class LLMService(Protocol):
    """What the rest of the application depends on."""

    async def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Yield generated tokens for a chat completion prompt."""
        ...


# --- Groq ------------------------------------------------------------------


class GroqLLMService:
    """Streaming Groq client with bounded, transparent rate-limit handling.

    The SDK's internal retry loop is disabled (``max_retries=0``) so retries
    are governed exclusively by :attr:`max_retries` below: at most one retry,
    only before any token has been produced, only when the provider supplied a
    ``retry-after`` hint that fits inside the retry window. This guarantees no
    unlimited retries and no duplicated partial output.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        max_retries: int = 1,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        client: object | None = None,
    ) -> None:
        if not api_key.strip():
            raise ConfigurationError("GROQ_API_KEY is required when LLM_PROVIDER=groq.")
        self.model = model
        self.max_retries = max(0, max_retries)
        self._client = client or AsyncGroq(
            api_key=api_key, timeout=timeout_seconds, max_retries=0
        )

    async def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        attempt = 0
        streamed_any = False
        correlation_id = uuid.uuid4().hex
        while True:
            try:
                stream = await self._client.chat.completions.create(  # type: ignore[attr-defined]
                    model=self.model,
                    messages=messages,
                    stream=True,
                )
                async for chunk in stream:
                    choices = getattr(chunk, "choices", None)
                    if not choices:
                        continue
                    delta = getattr(choices[0], "delta", None)
                    token = getattr(delta, "content", None) if delta is not None else None
                    if token:
                        streamed_any = True
                        yield token
                return
            except groq.RateLimitError as exc:
                delay = self._retry_delay(exc)
                can_retry = (
                    not streamed_any
                    and attempt < self.max_retries
                    and delay is not None
                    and delay <= MAX_RETRY_DELAY_SECONDS
                )
                self._log_provider_failure(
                    exc, streamed_any=streamed_any, correlation_id=correlation_id, will_retry=can_retry
                )
                if can_retry:
                    attempt += 1
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                raise LLMRateLimitError() from exc
            except groq.AuthenticationError as exc:
                self._log_provider_failure(exc, streamed_any=streamed_any, correlation_id=correlation_id)
                raise LLMAuthenticationError() from exc
            except groq.APITimeoutError as exc:
                # NB: APITimeoutError subclasses APIConnectionError — order matters.
                self._log_provider_failure(exc, streamed_any=streamed_any, correlation_id=correlation_id)
                raise LLMTimeoutError() from exc
            except groq.BadRequestError as exc:
                self._log_provider_failure(exc, streamed_any=streamed_any, correlation_id=correlation_id)
                raise LLMInvalidRequestError() from exc
            except groq.InternalServerError as exc:
                self._log_provider_failure(exc, streamed_any=streamed_any, correlation_id=correlation_id)
                raise LLMUnavailableError() from exc
            except groq.APIConnectionError as exc:
                self._log_provider_failure(exc, streamed_any=streamed_any, correlation_id=correlation_id)
                raise LLMNetworkError() from exc
            except groq.GroqError as exc:
                self._log_provider_failure(exc, streamed_any=streamed_any, correlation_id=correlation_id)
                raise LLMError() from exc

    def _log_provider_failure(
        self, exc: Exception, *, streamed_any: bool, correlation_id: str, will_retry: bool = False
    ) -> None:
        """Structured, secret-free provider-failure diagnostics (Phase 1/2).

        Never logs API keys, Authorization headers, env dumps, user content,
        provider error *messages*, or unredacted provider payloads — only a
        safe provider error *code*. `streamed_any` distinguishes failure
        before the first token vs mid-stream; `will_retry` notes bounded retry.
        """
        phase = "mid_stream" if streamed_any else "pre_stream"
        logger.warning(
            "provider=%s exception_class=%s http_status=%s provider_code=%s "
            "request_id=%s correlation_id=%s phase=%s will_retry=%s",
            PROVIDER_NAME,
            type(exc).__name__,
            getattr(exc, "status_code", None),
            _safe_provider_code(exc),
            getattr(exc, "request_id", None),
            correlation_id,
            phase,
            will_retry,
        )

    @staticmethod
    def _retry_delay(exc: groq.RateLimitError) -> float | None:
        """Parse the provider's ``retry-after`` hint (seconds), if present."""
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        if headers is None:
            return None
        raw = headers.get("retry-after")
        if raw is None:
            return None
        try:
            return max(0.0, float(raw))
        except (TypeError, ValueError):
            return None  # HTTP-date form: do not guess, do not retry


# --- Mock ------------------------------------------------------------------


class MockLLMService:
    """Deterministic provider used for local development and automated tests.

    Configurable failure modes let tests exercise every error path without
    making paid API calls.
    """

    FAIL_MODES = ("rate_limit", "authentication", "timeout", "unavailable", "crash")

    def __init__(
        self,
        response: str | None = None,
        *,
        delay_seconds: float = 0.0,
        fail_mode: str | None = None,
    ) -> None:
        if fail_mode is not None and fail_mode not in self.FAIL_MODES:
            raise ConfigurationError(f"Unknown mock fail_mode '{fail_mode}'.")
        self.response = response
        self.delay_seconds = delay_seconds
        self.fail_mode = fail_mode
        self.calls: list[list[dict[str, str]]] = []

    async def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        self.calls.append([dict(message) for message in messages])
        if self.fail_mode == "rate_limit":
            raise LLMRateLimitError()
        if self.fail_mode == "authentication":
            raise LLMAuthenticationError()
        if self.fail_mode == "timeout":
            raise LLMTimeoutError()
        if self.fail_mode == "unavailable":
            raise LLMUnavailableError()
        if self.fail_mode == "crash":
            raise RuntimeError("unexpected provider failure")

        text = self.response if self.response is not None else _default_response(messages)
        for token in _tokenize(text):
            if self.delay_seconds > 0:
                await asyncio.sleep(self.delay_seconds)
            yield token


def _default_response(messages: list[dict[str, str]]) -> str:
    question = next(
        (m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), ""
    )
    return (
        "**Mock DevAssist reply**\n\n"
        f"You asked: {question}\n\n"
        "```python\nprint('hello from the mock provider')\n```"
    )


def _safe_provider_code(exc: Exception) -> str | None:
    """Extract ONLY a safe provider error *code* (never the message/payload)."""
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict):
            code = err.get("code") or err.get("type")
            if isinstance(code, str) and code:
                return code
    return None


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"\S+\s*", text)
    return tokens or ([text] if text else [])


# --- Factory ---------------------------------------------------------------


def create_llm_service(settings: Settings, client: object | None = None) -> LLMService:
    """Build the configured provider. Raises on misconfiguration — live Groq
    mode never silently falls back to mock."""
    provider = settings.llm_provider
    if provider == MOCK_PROVIDER:
        return MockLLMService()
    if provider == GROQ_PROVIDER:
        if not settings.groq_api_key.strip():
            raise ConfigurationError(
                "GROQ_API_KEY is required when LLM_PROVIDER=groq."
            )
        return GroqLLMService(
            api_key=settings.groq_api_key, model=settings.groq_model, client=client
        )
    raise ConfigurationError(f"Unknown LLM_PROVIDER '{provider}'.")
