"""Integration: health and session endpoints."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ConfigurationError
from app.main import create_app
from tests.conftest import make_settings, upload


def test_health_returns_ok(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_exposes_no_secrets(client: TestClient):
    body = client.get("/health").text
    assert "gsk_" not in body
    assert "api_key" not in body.lower()
    assert "groq" not in body.lower()


def test_create_session_returns_uuid(client: TestClient):
    response = client.post("/sessions")
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    uuid.UUID(session_id)  # valid UUID


def test_sessions_are_unique(client: TestClient):
    first = client.post("/sessions").json()["session_id"]
    second = client.post("/sessions").json()["session_id"]
    assert first != second


def test_delete_existing_session(client: TestClient):
    session_id = client.post("/sessions").json()["session_id"]
    response = client.delete(f"/sessions/{session_id}")
    assert response.status_code == 200
    assert response.json() == {"status": "deleted", "session_id": session_id}
    # second delete → not found
    assert client.delete(f"/sessions/{session_id}").status_code == 404


def test_delete_unknown_session_returns_404(client: TestClient):
    response = client.delete(f"/sessions/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json()["code"] == "session_not_found"


def test_delete_malformed_session_returns_404_per_fr20(client: TestClient):
    # FR-20: invalid and unknown session identifiers both map to 404.
    response = client.delete("/sessions/not-a-uuid")
    assert response.status_code == 404
    assert response.json()["code"] == "invalid_session_id"


# --- AC-10: startup fails fast on invalid configuration ---------------------

def test_create_app_fails_fast_for_groq_without_key():
    """AC-10: LLM_PROVIDER=groq + missing GROQ_API_KEY → clear
    ConfigurationError at startup; never a silent fallback to mock."""
    with pytest.raises(ConfigurationError, match="GROQ_API_KEY"):
        create_app(make_settings(llm_provider="groq", groq_api_key=""))


def test_create_app_fails_fast_for_unknown_provider():
    with pytest.raises(ConfigurationError, match="LLM_PROVIDER"):
        create_app(make_settings(llm_provider="not-a-provider"))


def test_create_app_accepts_mock_without_any_key():
    app = create_app(make_settings(llm_provider="mock", groq_api_key=""))
    assert app.state.devassist.llm_service is not None


# --- AC-16: restarting the backend clears all state -------------------------

def test_restart_loses_all_data_ac16():
    """AC-16: a fresh app instance (≡ process restart) has no memory of
    previously created sessions or uploaded documents."""
    before = TestClient(create_app(make_settings(llm_provider="mock")))
    session_id = before.post("/sessions").json()["session_id"]
    assert upload(before, session_id, "notes.txt", b"hello restart", "text/plain").status_code == 200

    # Same settings, brand-new app object == fresh process state.
    after = TestClient(create_app(make_settings(llm_provider="mock")))
    assert after.request("DELETE", f"/sessions/{session_id}").status_code == 404
    assert upload(after, session_id, "notes.txt", b"hello restart", "text/plain").status_code == 404
    # And a session created before the restart cannot be re-used for chat:
    assert after.post("/sessions").json()["session_id"] != session_id


# --- Step 4 (Phase 1.5): safe, additive provider observability --------------

def test_status_reports_backend_and_provider_without_secrets(client: TestClient):
    response = client.get("/status")
    assert response.status_code == 200
    body = response.json()
    assert body["backend"] == "ok"
    assert body["provider"] == "mock"  # test suite forces explicit mock mode
    assert body["provider_initialized"] is True
    assert body["mock"] is True
    # no secrets / env dump / internals
    text = response.text.lower()
    assert "gsk_" not in text and "api_key" not in text
    assert "groq_api_key" not in text and "authorization" not in text


def test_status_is_additive_and_does_not_change_health(client: TestClient):
    # /health contract preserved (FR-84); /status is additive
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/status").status_code == 200
