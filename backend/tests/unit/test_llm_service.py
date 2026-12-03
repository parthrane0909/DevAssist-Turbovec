"""Unit tests: LLM providers — factory, mock determinism, Groq error mapping
and bounded rate-limit retries (FR-50..FR-53, FR-71..FR-73, AC-10, AC-11)."""

from __future__ import annotations

import json

import groq
import httpx
import pytest

from app.core.exceptions import (
    RATE_LIMIT_MESSAGE,
    ConfigurationError,
    LLMAuthenticationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.services.llm_service import (
    GroqLLMService,
    MockLLMService,
    create_llm_service,
)
from tests.conftest import make_settings

REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def response_with_status(status: int, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(status, request=REQUEST, headers=headers or {})


def rate_limit_error(retry_after: str | None = None) -> groq.RateLimitError:
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    return groq.RateLimitError("rate limited", response=response_with_status(429, headers), body=None)


class FakeTokenStream:
    def __init__(self, tokens: list[str]) -> None:
        self._tokens = list(tokens)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._tokens:
            raise StopAsyncIteration
        token = self._tokens.pop(0)
        delta = type("Delta", (), {"content": token})()
        choice = type("Choice", (), {"delta": delta})()
        return type("Chunk", (), {"choices": [choice]})()


class FakeCompletions:
    """Scripted `chat.completions.create`: pops plan items, repeating the last."""

    def __init__(self, plan: list) -> None:
        self.plan = list(plan)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        item = self.plan.pop(0) if len(self.plan) > 1 else self.plan[0]
        if isinstance(item, Exception):
            raise item
        return FakeTokenStream(item)


class FakeClient:
    def __init__(self, plan: list) -> None:
        self.completions = FakeCompletions(plan)
        self.chat = type("Chat", (), {"completions": self.completions})()


def groq_service(plan: list, max_retries: int = 1) -> GroqLLMService:
    return GroqLLMService(
        api_key="gsk_test_key", model="test-model", max_retries=max_retries, client=FakeClient(plan)
    )


async def collect(service: GroqLLMService, messages: list[dict] | None = None) -> list[str]:
    prompt = messages or [{"role": "user", "content": "hi"}]
    return [token async for token in service.stream(prompt)]


class TestFactory:
    def test_mock_provider_selected(self):
        service = create_llm_service(make_settings(llm_provider="mock"))
        assert isinstance(service, MockLLMService)

    def test_groq_provider_selected_with_key(self):
        service = create_llm_service(make_settings(llm_provider="groq", groq_api_key="gsk_x"))
        assert isinstance(service, GroqLLMService)

    def test_groq_without_key_fails_fast(self):
        with pytest.raises(ConfigurationError):
            create_llm_service(make_settings(llm_provider="groq", groq_api_key=""))

    def test_unknown_provider_rejected(self):
        with pytest.raises(ConfigurationError):
            create_llm_service(make_settings(llm_provider="openai"))

    def test_groq_constructor_requires_key(self):
        with pytest.raises(ConfigurationError):
            GroqLLMService(api_key="  ", model="m")


class TestGroqStreaming:
    async def test_streams_tokens_in_order(self):
        service = groq_service([["Hello", " from", " Groq"]])
        tokens = await collect(service)
        assert tokens == ["Hello", " from", " Groq"]
        assert service._client.completions.calls == 1

    async def test_empty_choices_are_skipped(self):
        empty_chunk = type("Chunk", (), {"choices": []})()

        class EmptyStream:
            def __aiter__(self):
                return self

            async def __anext__(self):
                if hasattr(self, "done"):
                    raise StopAsyncIteration
                self.done = True
                return empty_chunk

        async def create(**kwargs):
            return EmptyStream()

        client = FakeClient([])
        client.completions.create = create  # type: ignore[method-assign]
        service = GroqLLMService(api_key="k", model="m", client=client)
        assert await collect(service) == []


class TestRateLimitHandling:
    async def test_rate_limit_surfaces_exact_user_message(self):
        service = groq_service([rate_limit_error()], max_retries=3)
        with pytest.raises(LLMRateLimitError) as exc:
            await collect(service)
        assert exc.value.message == RATE_LIMIT_MESSAGE

    async def test_retry_happens_when_retry_after_provided(self):
        service = groq_service([rate_limit_error(retry_after="0"), ["recovered"]], max_retries=1)
        tokens = await collect(service)
        assert tokens == ["recovered"]
        assert service._client.completions.calls == 2

    async def test_no_retry_without_retry_after_hint(self):
        service = groq_service([rate_limit_error()], max_retries=5)
        with pytest.raises(LLMRateLimitError):
            await collect(service)
        assert service._client.completions.calls == 1  # bounded, no blind retries

    async def test_no_retry_when_hint_exceeds_retry_window(self):
        service = groq_service([rate_limit_error(retry_after="120")], max_retries=5)
        with pytest.raises(LLMRateLimitError):
            await collect(service)
        assert service._client.completions.calls == 1

    async def test_retries_are_fully_exhausted(self):
        service = groq_service([rate_limit_error(retry_after="0")], max_retries=1)
        with pytest.raises(LLMRateLimitError):
            await collect(service)
        assert service._client.completions.calls == 2  # 1 attempt + 1 bounded retry

    async def test_no_partial_output_duplicated_after_retry(self):
        service = groq_service([rate_limit_error(retry_after="0"), ["fresh"]], max_retries=1)
        tokens = await collect(service)
        assert tokens == ["fresh"]  # first attempt produced nothing before failing


class TestOtherProviderErrors:
    async def test_authentication_error(self):
        error = groq.AuthenticationError(
            "unauthorized", response=response_with_status(401), body=None
        )
        with pytest.raises(LLMAuthenticationError):
            await collect(groq_service([error]))

    async def test_timeout_error(self):
        with pytest.raises(LLMTimeoutError):
            await collect(groq_service([groq.APITimeoutError(request=REQUEST)]))

    async def test_bad_request_error(self):
        error = groq.BadRequestError("bad", response=response_with_status(400), body=None)
        with pytest.raises(LLMInvalidRequestError):
            await collect(groq_service([error]))

    async def test_server_error_maps_to_unavailable(self):
        error = groq.InternalServerError("boom", response=response_with_status(500), body=None)
        with pytest.raises(LLMUnavailableError):
            await collect(groq_service([error]))

    async def test_connection_error_maps_to_unavailable(self):
        error = groq.APIConnectionError(request=REQUEST)
        with pytest.raises(LLMUnavailableError):
            await collect(groq_service([error]))


class TestMockProvider:
    async def test_streams_deterministic_response(self):
        service = MockLLMService(response="fixed answer")
        tokens = [token async for token in service.stream([{"role": "user", "content": "q"}])]
        assert "".join(tokens) == "fixed answer"
        assert service.calls  # prompts are recorded for inspection

    async def test_default_response_echoes_the_question(self):
        service = MockLLMService()
        messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "How do I sort?"}]
        text = "".join([token async for token in service.stream(messages)])
        assert "How do I sort?" in text

    @pytest.mark.parametrize(
        "mode,expected",
        [
            ("rate_limit", LLMRateLimitError),
            ("authentication", LLMAuthenticationError),
            ("timeout", LLMTimeoutError),
            ("unavailable", LLMUnavailableError),
        ],
    )
    async def test_failure_modes(self, mode, expected):
        service = MockLLMService(fail_mode=mode)
        with pytest.raises(expected):
            _ = [t async for t in service.stream([{"role": "user", "content": "q"}])]

    async def test_rate_limit_failure_uses_exact_message(self):
        service = MockLLMService(fail_mode="rate_limit")
        with pytest.raises(LLMRateLimitError) as exc:
            _ = [t async for t in service.stream([{"role": "user", "content": "q"}])]
        assert exc.value.message == RATE_LIMIT_MESSAGE

    def test_unknown_fail_mode_rejected(self):
        with pytest.raises(ConfigurationError):
            MockLLMService(fail_mode="explode")

    async def test_error_is_raised_before_any_token(self):
        service = MockLLMService(response="never sent", fail_mode="rate_limit")
        produced: list[str] = []
        with pytest.raises(LLMRateLimitError):
            async for token in service.stream([{"role": "user", "content": "q"}]):
                produced.append(token)
        assert produced == []


def test_rate_limit_message_is_exact():
    """The documented user-facing message must never drift."""
    assert RATE_LIMIT_MESSAGE == (
        "Traffic is high. Please wait 10 seconds before asking again."
    )
    assert json.dumps({"message": RATE_LIMIT_MESSAGE})  # serializable
