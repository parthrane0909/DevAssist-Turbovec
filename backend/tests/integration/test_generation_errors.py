"""Integration: generation-error semantics (Phase 3/4/5 + Phase 7).

An LLM generation failure ≠ WebSocket failure. Exactly one terminal event per
generation; connection stays open; a subsequent message (incl. retry) succeeds
on the same socket; no silent mock fallback.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.core.exceptions import (
    RATE_LIMIT_MESSAGE,
    LLMAuthenticationError,
    LLMInvalidRequestError,
    LLMNetworkError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.main import create_app
from tests.conftest import make_settings

GENERIC = "An error occurred while generating your response."


def _app(llm_service):
    return create_app(make_settings(llm_provider="mock"), llm_service=llm_service)


def _collect_until_terminal(websocket, limit: int = 500) -> list[dict]:
    events: list[dict] = []
    for _ in range(limit):
        event = websocket.receive_json()
        events.append(event)
        if event.get("status") in ("done", "error"):
            break
    return events


class FailOnceThenEcho:
    """First call fails with a typed error; retry succeeds. No mock fallback."""

    def __init__(self, error) -> None:
        self._error = error
        self._failed = False
        self.calls = 0

    async def stream(self, messages):
        self.calls += 1
        if not self._failed:
            self._failed = True
            raise self._error
        yield "ok after retry"


def _terminal_count(events: list[dict]) -> int:
    return sum(1 for e in events if e.get("status") in ("done", "error"))


def test_exactly_one_terminal_event_on_failure():
    app = _app(FailOnceThenEcho(LLMUnavailableError()))
    client = TestClient(app)
    sid = client.post("/sessions").json()["session_id"]
    with client.websocket_connect(f"/ws/chat?session_id={sid}") as ws:
        ws.send_text(json.dumps({"message": "hello"}))
        events = _collect_until_terminal(ws)
    assert _terminal_count(events) == 1
    assert events[-1]["status"] == "error"
    assert not any(e.get("status") == "done" for e in events)


def test_ws_stays_open_and_subsequent_message_succeeds_same_connection():
    """KEY Phase-3 guarantee: app-level error ≠ WS error; no reconnect needed."""
    llm = FailOnceThenEcho(LLMUnavailableError())
    app = _app(llm)
    client = TestClient(app)
    sid = client.post("/sessions").json()["session_id"]
    with client.websocket_connect(f"/ws/chat?session_id={sid}") as ws:  # one socket
        ws.send_text(json.dumps({"message": "first"}))
        ev1 = _collect_until_terminal(ws)
        assert ev1[-1]["status"] == "error"
        # same connection, no reconnect:
        ws.send_text(json.dumps({"message": "second"}))
        ev2 = _collect_until_terminal(ws)
        assert ev2[-1]["status"] == "done"
        assert _terminal_count(ev1) == 1 and _terminal_count(ev2) == 1
    # no silent fallback: provider isn't mock; it raised once then streamed real output
    assert llm.calls == 2


def test_retry_flag_does_not_duplicate_user_message():
    """Phase 5: retry re-sends original; backend doesn't re-record user."""
    llm = FailOnceThenEcho(LLMUnavailableError())
    app = _app(llm)
    client = TestClient(app)
    sid = client.post("/sessions").json()["session_id"]
    with client.websocket_connect(f"/ws/chat?session_id={sid}") as ws:
        ws.send_text(json.dumps({"message": "original question"}))
        _collect_until_terminal(ws)  # error
        ws.send_text(json.dumps({"message": "original question", "retry": True}))
        _collect_until_terminal(ws)  # done

    history = app.state.devassist.session_service.get_history(sid)
    users = [m.content for m in history if m.role == "user"]
    assistants = [m.content for m in history if m.role == "assistant"]
    assert users == ["original question"]  # NOT duplicated
    assert assistants == ["ok after retry"]  # only successful assistant recorded once


def test_typed_error_messages_are_user_safe():
    """Phase 4 mapping; no raw exception text leaked."""
    cases = [
        (LLMAuthenticationError(), "Groq authentication failed. Check your API key."),
        (LLMInvalidRequestError(), "The configured Groq model or request is invalid."),
        (LLMRateLimitError(), RATE_LIMIT_MESSAGE),
        (LLMUnavailableError(), "The AI provider is temporarily unavailable. Please try again."),
        (LLMNetworkError(), "Unable to reach the AI provider. Check your connection."),
        (LLMTimeoutError(), "The AI provider took too long to respond."),
    ]
    for error, expected in cases:
        app = _app(FailOnceThenEcho(error))
        client = TestClient(app)
        sid = client.post("/sessions").json()["session_id"]
        with client.websocket_connect(f"/ws/chat?session_id={sid}") as ws:
            ws.send_text(json.dumps({"message": "q"}))
            events = _collect_until_terminal(ws)
        assert events[-1]["status"] == "error"
        assert events[-1]["message"] == expected
        assert "Traceback" not in events[-1]["message"]
        assert "gsk_" not in events[-1]["message"]


def test_unexpected_provider_failure_uses_generic_safe_message():
    class Crashing:
        async def stream(self, messages):
            raise RuntimeError("internal detail gsk_secret-123 should not leak")
            yield

    app = _app(Crashing())
    client = TestClient(app)
    sid = client.post("/sessions").json()["session_id"]
    with client.websocket_connect(f"/ws/chat?session_id={sid}") as ws:
        ws.send_text(json.dumps({"message": "q"}))
        events = _collect_until_terminal(ws)
    last = events[-1]
    assert last["status"] == "error" and last["message"] == GENERIC
    assert last["error"] == GENERIC  # GAP-004
    assert "gsk_secret-123" not in json.dumps(events)  # no secret leak
    assert "gsk_secret" not in json.dumps(events)
