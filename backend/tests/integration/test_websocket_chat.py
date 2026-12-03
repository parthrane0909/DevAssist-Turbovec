"""Integration: WebSocket chat protocol (FR-60..FR-64, AC-10..AC-12).

All LLM traffic uses injected mock providers — no Groq calls are made.
"""

from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from fastapi.websockets import WebSocketDisconnect

from app.core.exceptions import GENERIC_GENERATION_ERROR, RATE_LIMIT_MESSAGE
from app.main import create_app
from app.services.llm_service import MockLLMService
from tests.conftest import make_settings, upload

RAG_MARKER = "TURBOVEC retention protocol delta-42"


def receive_events(client: TestClient, session_id: str, message: str, limit: int = 500) -> list[dict]:
    """Send one message and collect events until a terminal status."""
    events: list[dict] = []
    with client.websocket_connect(f"/ws/chat?session_id={session_id}") as websocket:
        websocket.send_text(json.dumps({"message": message}))
        for _ in range(limit):
            event = websocket.receive_json()
            events.append(event)
            if event.get("status") in ("done", "error"):
                break
    return events


def test_streamed_tokens_assemble_into_the_response(client: TestClient, session_id: str):
    events = receive_events(client, session_id, "How do I fix a deadlock?")
    assert events[0] == {"status": "started"}
    assert events[-1] == {"status": "done"}
    token_events = [e for e in events if "token" in e]
    assert len(token_events) >= 1
    assert all(e["status"] == "streaming" for e in token_events)
    assembled = "".join(e["token"] for e in token_events)
    assert "How do I fix a deadlock?" in assembled  # mock echoes the question
    assert assembled  # non-empty


def test_history_is_recorded_for_both_roles(client: TestClient, state, session_id: str):
    receive_events(client, session_id, "Explain context managers.")
    history = state.session_service.get_history(session_id)
    assert [m.role for m in history] == ["user", "assistant"]
    assert history[0].content == "Explain context managers."


def test_invalid_json_yields_error_event(client: TestClient, session_id: str):
    with client.websocket_connect(f"/ws/chat?session_id={session_id}") as websocket:
        websocket.send_text("not json at all")
        event = websocket.receive_json()
    assert event["status"] == "error"
    assert "Invalid message format" in event["message"]


def test_blank_message_yields_error_event(client: TestClient, session_id: str):
    with client.websocket_connect(f"/ws/chat?session_id={session_id}") as websocket:
        websocket.send_text(json.dumps({"message": "   "}))
        event = websocket.receive_json()
    assert event["status"] == "error"


def test_oversized_message_yields_error_event(client: TestClient, session_id: str):
    with client.websocket_connect(f"/ws/chat?session_id={session_id}") as websocket:
        websocket.send_text(json.dumps({"message": "x" * 5000}))
        event = websocket.receive_json()
    assert event["status"] == "error"
    # C7 (FR-73): a valid-JSON but over-long message gets a specific,
    # informative message — not the misleading "Invalid message format" hint.
    assert event["message"] == "Message is too long. The maximum length is 4000 characters."


def test_unknown_session_is_rejected_with_4404(client: TestClient):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/chat?session_id={uuid.uuid4()}") as websocket:
            websocket.receive_json()
    assert exc.value.code == 4404


def test_missing_session_param_is_rejected(client: TestClient):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws/chat") as websocket:
            websocket.receive_json()
    assert exc.value.code == 4404


def test_malformed_session_param_is_rejected(client: TestClient):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws/chat?session_id=oops") as websocket:
            websocket.receive_json()
    assert exc.value.code == 4404


def test_connection_stays_open_and_reusable(client: TestClient, session_id: str):
    """One socket can serve multiple sequential questions (no reconnect needed)."""
    with client.websocket_connect(f"/ws/chat?session_id={session_id}") as websocket:
        for question in ("first question", "second question"):
            websocket.send_text(json.dumps({"message": question}))
            statuses = []
            while True:
                event = websocket.receive_json()
                statuses.append(event.get("status"))
                if event.get("status") in ("done", "error"):
                    break
            assert statuses[0] == "started"
            assert statuses[-1] == "done"


def test_session_deleted_mid_connection_yields_terminal_error(client: TestClient):
    """Audit regression C2 (FR-63): a session deleted while the socket is open
    must produce a terminal `error` event, not a raw close (1011) with no event."""
    session = client.post("/sessions").json()["session_id"]
    with client.websocket_connect(f"/ws/chat?session_id={session}") as websocket:
        assert client.delete(f"/sessions/{session}").status_code == 200
        websocket.send_text(json.dumps({"message": "still there?"}))
        event = websocket.receive_json()
        while event.get("status") not in ("done", "error"):
            event = websocket.receive_json()
    assert event["status"] == "error"
    assert "session" in event["message"].lower()


class TestOriginPolicy:
    """Audit regression C3 (NFR-01): CORS does not cover WebSocket upgrades,
    so the allowed-origins policy is enforced on the WS handshake too."""

    def test_disallowed_origin_is_rejected_with_4403(self, client: TestClient, session_id: str):
        with pytest.raises(WebSocketDisconnect) as exc:
            with client.websocket_connect(
                f"/ws/chat?session_id={session_id}",
                headers={"Origin": "https://evil.example"},
            ) as websocket:
                websocket.receive_json()
        assert exc.value.code == 4403

    def test_allowed_origin_connects_and_chats(self, client: TestClient, session_id: str):
        with client.websocket_connect(
            f"/ws/chat?session_id={session_id}",
            headers={"Origin": "http://localhost:5173"},
        ) as websocket:
            websocket.send_text(json.dumps({"message": "hello"}))
            statuses = []
            while True:
                event = websocket.receive_json()
                statuses.append(event.get("status"))
                if event.get("status") in ("done", "error"):
                    break
        assert statuses[0] == "started" and statuses[-1] == "done"

    def test_missing_origin_is_allowed_for_non_browser_clients(
        self, client: TestClient, session_id: str
    ):
        # Browsers always send Origin; scripts/tests often omit it. No Origin
        # header must not be treated as an attack.
        with client.websocket_connect(f"/ws/chat?session_id={session_id}") as websocket:
            websocket.send_text(json.dumps({"message": "hello"}))
            event = websocket.receive_json()
        assert event == {"status": "started"}


class TestRateLimit:
    @pytest.fixture()
    def limited_client(self):
        app = create_app(
            make_settings(llm_provider="mock"),
            llm_service=MockLLMService(fail_mode="rate_limit"),
        )
        return TestClient(app)

    def test_rate_limit_error_event_uses_documented_message(self, limited_client):
        session = limited_client.post("/sessions").json()["session_id"]
        events = receive_events(limited_client, session, "hello")
        assert events[0] == {"status": "started"}
        assert events[-1]["status"] == "error"
        assert events[-1]["message"] == RATE_LIMIT_MESSAGE

    def test_no_tokens_after_rate_limit_error(self, limited_client):
        session = limited_client.post("/sessions").json()["session_id"]
        events = receive_events(limited_client, session, "hello")
        assert not [e for e in events if "token" in e]


class TestProviderFailure:
    @pytest.fixture()
    def crashing_client(self):
        app = create_app(
            make_settings(llm_provider="mock"),
            llm_service=MockLLMService(fail_mode="crash"),
        )
        return TestClient(app)

    def test_unexpected_failure_sends_safe_error_event(self, crashing_client):
        session = crashing_client.post("/sessions").json()["session_id"]
        events = receive_events(crashing_client, session, "hello")
        last = events[-1]
        assert last["status"] == "error" and last["message"] == GENERIC_GENERATION_ERROR
        assert last["error"] == GENERIC_GENERATION_ERROR  # GAP-004: documented `error` key
        # internal exception details never leak to the client
        assert "Traceback" not in json.dumps(events)


class TestRagContextOverTheWire:
    def test_uploaded_document_context_reaches_the_llm(
        self, client: TestClient, llm: MockLLMService, session_id: str
    ):
        upload(client, session_id, "spec.md", f"# Spec\n{RAG_MARKER} is the checksum.\n".encode())
        receive_events(client, session_id, "What is the retention protocol?")

        assert llm.calls, "LLM was never invoked"
        system_prompt = llm.calls[-1][0]["content"]
        assert RAG_MARKER in system_prompt
        assert "UNTRUSTED" in system_prompt

    def test_question_without_documents_gets_no_context(
        self, client: TestClient, llm: MockLLMService, session_id: str
    ):
        receive_events(client, session_id, "How do reverse a linked list?")
        system_prompt = llm.calls[-1][0]["content"]
        assert "RAG CONTEXT" not in system_prompt
        assert "software engineering" in system_prompt  # still programming-only

    def test_context_is_scoped_to_the_owning_session(
        self, client: TestClient, llm: MockLLMService, session_id: str, other_session_id: str
    ):
        upload(client, session_id, "spec.md", f"# Spec\n{RAG_MARKER}\n".encode())
        receive_events(client, other_session_id, "What does the spec say?")
        system_prompt = llm.calls[-1][0]["content"]
        assert RAG_MARKER not in system_prompt  # other session's docs never leak
