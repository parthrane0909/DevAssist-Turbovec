"""Health check + safe provider status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.config import MOCK_PROVIDER
from app.schemas.status import ProviderStatus
from app.schemas.upload import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["health"])
async def health() -> HealthResponse:
    """Liveness probe — exposes no configuration or credentials."""
    return HealthResponse(status="ok")


@router.get("/status", response_model=ProviderStatus, tags=["health"])
async def status(request: Request) -> ProviderStatus:
    """Safe, additive provider status (no secrets, no env dump, no internals).

    backend connectivity = this endpoint responds; provider = selected
    provider; provider_initialized = client constructed (not "reachable");
    mock = mock mode (no real inference). WebSocket connectivity is a
    client-side signal and is reported by the frontend, not here.
    """
    state = request.app.state.devassist
    provider = state.settings.llm_provider
    return ProviderStatus(
        backend="ok",
        provider=provider,
        provider_initialized=state.llm_service is not None,
        mock=provider == MOCK_PROVIDER,
        model=(state.settings.groq_model if provider == "groq" else None),
    )
