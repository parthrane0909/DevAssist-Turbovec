"""Safe, secret-free provider status.

Never contains API keys, Authorization headers, environment dumps, or internal
error details. `provider_initialized` means the LLM client was constructed at
startup — it is NOT proof that the provider is reachable or the key is valid.
"""

from __future__ import annotations

from pydantic import BaseModel


class ProviderStatus(BaseModel):
    backend: str = "ok"  # this endpoint responded; backend process is up
    provider: str  # selected provider: "groq" | "mock" (not a secret)
    provider_initialized: bool  # LLM service constructed at startup (not "reachable")
    mock: bool  # mock mode active; output is not real inference
    model: str | None = None  # configured model name (not a secret); None when mock
