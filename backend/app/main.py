"""FastAPI application factory.

Modular by design: routes, services, repositories and schemas live in their
own packages — this module only wires them together.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import health, sessions, upload
from app.api.websocket import chat as chat_ws
from app.core.config import Settings, get_settings
from app.core.exceptions import INTERNAL_ERROR_MESSAGE, DevAssistError
from app.core.lifecycle import lifespan
from app.core.logging import configure_logging, get_logger
from app.core.state import build_state

APP_TITLE = "DevAssist Chatbot API"
APP_VERSION = "1.0.0"


def create_app(
    settings: Settings | None = None,
    llm_service: object | None = None,
) -> FastAPI:
    """Build the application. ``llm_service`` lets tests inject a mock."""
    resolved_settings = settings or get_settings()
    configure_logging()

    state = build_state(resolved_settings, llm_service)  # type: ignore[arg-type]

    app = FastAPI(
        title=APP_TITLE,
        version=APP_VERSION,
        description="Programming-only RAG chatbot with local embeddings and streaming.",
        lifespan=lifespan,
    )
    app.state.devassist = state

    @app.exception_handler(DevAssistError)
    async def handle_typed_error(request: Request, exc: DevAssistError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        get_logger("devassist.api").exception(
            "Unhandled error on %s %s", request.method, request.url.path
        )
        return JSONResponse(
            status_code=500,
            content={"detail": INTERNAL_ERROR_MESSAGE, "code": "internal_error"},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.allowed_origins_list,
        allow_origin_regex=r"^https://[a-z0-9-]+\.trycloudflare\.com$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(sessions.router)
    app.include_router(upload.router)
    app.include_router(chat_ws.router)
    return app


# Module-level instance for `uvicorn app.main:app`.
# Configuration problems (e.g. LLM_PROVIDER=groq without GROQ_API_KEY) fail
# fast here with a clear error instead of failing on the first request.
app = create_app()

if __name__ == "__main__":  # pragma: no cover - convenience entry point
    logging.basicConfig(level=logging.INFO)
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
