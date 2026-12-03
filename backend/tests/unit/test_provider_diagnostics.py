"""Unit tests: safe structured provider-failure diagnostics (Phase 1/2).

`llm_unavailable` must be diagnosable WITHOUT logging secrets, auth headers,
user content, or unredacted provider payloads. Typed hierarchy preserved;
network failure (APIConnectionError) is distinguished from provider 5xx.
"""

from __future__ import annotations

import logging

import groq
import pytest

from app.core.exceptions import LLMNetworkError, LLMUnavailableError
from tests.unit.test_llm_service import (
    REQUEST,
    collect,
    groq_service,
    response_with_status,
)

SECRET_KEY = "gsk_test_key"  # the dummy key groq_service uses; must never be logged
SECRET_USER = "SECRET-USER-CONTENT-123"


class _StreamThenError:
    """Yields tokens, then raises (failure after some streamed tokens)."""

    def __init__(self, tokens: list[str], error: Exception) -> None:
        self._tokens = list(tokens)
        self._error = error

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._tokens:
            token = self._tokens.pop(0)
            delta = type("Delta", (), {"content": token})()
            return type("Chunk", (), {"choices": [type("Choice", (), {"delta": delta})()]})()
        raise self._error


class _StreamingFakeClient:
    def __init__(self, stream) -> None:
        self._stream = stream
        self.calls = 0
        self.completions = self
        self.chat = type("Chat", (), {"completions": self})()

    async def create(self, **kwargs):
        self.calls += 1
        return self._stream


async def test_internal_server_error_maps_to_unavailable_with_safe_log(caplog):
    err = groq.InternalServerError("boom", response=response_with_status(500), body=None)
    svc = groq_service([err])
    with caplog.at_level(logging.WARNING, logger="devassist.llm"):
        with pytest.raises(LLMUnavailableError):
            await collect(svc, messages=[{"role": "user", "content": SECRET_USER}])
    rec = " ".join(r.getMessage() for r in caplog.records)
    # structured, safe diagnostics
    assert "provider=groq" in rec
    assert "exception_class=InternalServerError" in rec
    assert "http_status=500" in rec
    assert "phase=pre_stream" in rec
    assert "correlation_id=" in rec
    # never secrets / auth / user content / unredacted payload
    assert SECRET_KEY not in rec
    assert SECRET_USER not in rec
    assert "authorization" not in rec.lower()
    assert "gsk_" not in rec


async def test_api_connection_error_maps_to_network_and_is_unavailable_subclass(caplog):
    err = groq.APIConnectionError(request=REQUEST)
    svc = groq_service([err])
    with caplog.at_level(logging.WARNING, logger="devassist.llm"):
        with pytest.raises(LLMNetworkError) as exc:
            await collect(svc)
    assert isinstance(exc.value, LLMUnavailableError)  # typed hierarchy preserved
    assert exc.value.code == "llm_network"
    rec = " ".join(r.getMessage() for r in caplog.records)
    assert "exception_class=APIConnectionError" in rec
    assert SECRET_KEY not in rec


async def test_safe_provider_error_code_extracted_not_message(caplog):
    err = groq.BadRequestError(
        "provider message that might echo user content SECRET-USER-CONTENT-123",
        response=response_with_status(400),
        body={"error": {"code": "model_not_found", "message": "nope"}},
    )
    svc = groq_service([err])
    with caplog.at_level(logging.WARNING, logger="devassist.llm"):
        with pytest.raises(Exception):
            await collect(svc, messages=[{"role": "user", "content": SECRET_USER}])
    rec = " ".join(r.getMessage() for r in caplog.records)
    assert "provider_code=model_not_found" in rec  # safe code extracted
    assert "provider message that might echo" not in rec  # message NOT logged
    assert SECRET_USER not in rec


async def test_failure_before_first_token_phase(caplog):
    err = groq.InternalServerError("x", response=response_with_status(500), body=None)
    svc = groq_service([err])
    with caplog.at_level(logging.WARNING, logger="devassist.llm"):
        with pytest.raises(LLMUnavailableError):
            await collect(svc)
    assert "phase=pre_stream" in " ".join(r.getMessage() for r in caplog.records)


async def test_failure_after_partial_tokens_midstream_no_retry_no_duplicate(caplog):
    """Partial output already streamed → NOT retried (no duplicate), error raised once."""
    err = groq.InternalServerError("x", response=response_with_status(500), body=None)
    client = _StreamingFakeClient(_StreamThenError(["Hello", " world"], err))
    svc = groq_service([err], max_retries=1)
    svc._client = client  # type: ignore[assignment]
    got: list[str] = []
    with caplog.at_level(logging.WARNING, logger="devassist.llm"):
        with pytest.raises(LLMUnavailableError):
            async for tok in svc.stream([{"role": "user", "content": "hi"}]):
                got.append(tok)
    assert got == ["Hello", " world"]  # partial tokens delivered exactly once
    assert client.calls == 1  # NOT retried mid-stream (no duplicated partial output)
    assert "phase=mid_stream" in " ".join(r.getMessage() for r in caplog.records)


async def test_rate_limit_is_not_converted_to_generic_unavailable():
    err = groq.RateLimitError("rl", response=response_with_status(429, {"retry-after": "999"}), body=None)
    svc = groq_service([err], max_retries=1)
    with pytest.raises(Exception) as exc:
        await collect(svc)
    assert exc.value.__class__.__name__ == "LLMRateLimitError"
