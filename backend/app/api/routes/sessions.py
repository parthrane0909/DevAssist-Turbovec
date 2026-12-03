"""Session lifecycle endpoints (additive — required by FR-83)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.state import AppState
from app.schemas.upload import DeleteSessionResponse, SessionResponse

router = APIRouter()


def get_state(request: Request) -> AppState:
    return request.app.state.devassist


@router.post("/sessions", response_model=SessionResponse, status_code=201, tags=["sessions"])
async def create_session(request: Request) -> SessionResponse:
    """Create a transient in-memory session and return its UUID."""
    session = get_state(request).session_service.create()
    return SessionResponse(session_id=session.session_id)


@router.delete("/sessions/{session_id}", response_model=DeleteSessionResponse, tags=["sessions"])
async def delete_session(session_id: str, request: Request) -> DeleteSessionResponse:
    """Delete a session together with its documents, chunks and index."""
    state = get_state(request)
    session = state.session_service.get(session_id)
    state.session_service.delete(session.session_id)
    return DeleteSessionResponse(status="deleted", session_id=session.session_id)
