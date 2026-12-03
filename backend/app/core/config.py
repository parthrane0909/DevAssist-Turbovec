"""Application configuration loaded from the environment / .env file.

No credentials are hard-coded here. Values come from the process environment
or from a local (git-ignored) `.env` file, mirroring `.env.example`.
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.exceptions import ConfigurationError

MOCK_PROVIDER = "mock"
GROQ_PROVIDER = "groq"
VALID_PROVIDERS = (GROQ_PROVIDER, MOCK_PROVIDER)

# Audit robustness fix: load `.env` relative to this package (backend/), not
# the process working directory, so `backend/.env` is found no matter where
# the app is launched from. `.env.example` is never loaded; explicit
# `_env_file=None` (tests) still disables file loading entirely.
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Typed application settings (Pydantic v2 + pydantic-settings)."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- LLM provider -----------------------------------------------------
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    llm_provider: str = MOCK_PROVIDER

    # --- Embeddings / vector search --------------------------------------
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    vector_store: str = "turbovec"  # TurboVec IdMapIndex; FAISS removed

    # --- Document ingestion ----------------------------------------------
    max_file_size_mb: int = 5
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k: int = 3
    max_rag_context_tokens: int = 3900

    # --- HTTP / environment ----------------------------------------------
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    app_env: str = "development"

    # --- Derived values ---------------------------------------------------
    @property
    def max_file_size_bytes(self) -> int:
        """The documented "5 MB" limit, interpreted as 5 MiB (assumption A-01)."""
        return self.max_file_size_mb * 1024 * 1024

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    def validate(self) -> None:
        """Fail fast on impossible configuration (never logs secrets)."""
        provider = (self.llm_provider or "").strip().lower()
        if provider not in VALID_PROVIDERS:
            raise ConfigurationError(
                f"Invalid LLM_PROVIDER '{provider}'. Expected one of: {', '.join(VALID_PROVIDERS)}."
            )
        self.llm_provider = provider
        if provider == GROQ_PROVIDER and not self.groq_api_key.strip():
            raise ConfigurationError(
                "GROQ_API_KEY is required when LLM_PROVIDER=groq. "
                "Set GROQ_API_KEY in backend/.env, or set LLM_PROVIDER=mock for local development."
            )
        if self.chunk_size <= 0:
            raise ConfigurationError("CHUNK_SIZE must be a positive integer.")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ConfigurationError("CHUNK_OVERLAP must be >= 0 and smaller than CHUNK_SIZE.")
        if self.top_k <= 0:
            raise ConfigurationError("TOP_K must be a positive integer.")
        if self.max_rag_context_tokens <= 0:
            raise ConfigurationError("MAX_RAG_CONTEXT_TOKENS must be a positive integer.")
        if self.max_file_size_mb <= 0:
            raise ConfigurationError("MAX_FILE_SIZE_MB must be a positive integer.")
            
    def is_origin_allowed(self, origin: str) -> bool:
        # Allow explicitly configured origins.
        if origin in self.allowed_origins_list:
            return True

        # Allow HTTPS Cloudflare Quick Tunnel subdomains.
        try:
            from urllib.parse import urlsplit

            parsed = urlsplit(origin)

            return (
                parsed.scheme == "https"
                and parsed.hostname is not None
                and parsed.hostname.endswith(".trycloudflare.com")
                and parsed.port is None
                and parsed.path == ""
                and parsed.query == ""
                and parsed.fragment == ""
                and parsed.username is None
                and parsed.password is None
            )
        except ValueError:
            return False


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the process-wide settings instance (built on first use)."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings_cache() -> None:
    """Used by tests to pick up changed environment variables."""
    global _settings
    _settings = None
    

