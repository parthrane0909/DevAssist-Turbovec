"""WebSocket chat endpoint: ``/ws/chat?session_id=<UUID>``.

Inbound (documented original format)::

    {"message": "How do I fix this bug?"}

Outbound events (documented shapes preserved)::

    {"status": "started"}                       (additive)
    {"token": "Try", "status": "streaming"}
    {"status": "done"}
    {"status": "error", "message": "..."}       (additive)

Every request that keeps its connection open ends in ``done`` or ``error``.
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.core.exceptions import GENERIC_GENERATION_ERROR, DevAssistError, LLMError
from app.core.state import AppState
from app.schemas.chat import ChatMessageIn
from app.schemas.websocket import (
    done_event,
    error_event,
    sources_event,
    started_event,
    token_event,
)
from app.services.retrieval_service import RetrievedChunk

router = APIRouter()

WS_UNKNOWN_SESSION_CODE = 4404
WS_FORBIDDEN_ORIGIN_CODE = 4403
INVALID_MESSAGE_HINT = 'Invalid message format. Expected JSON: {"message": "your question"}'
MESSAGE_TOO_LONG_HINT = "Message is too long. The maximum length is 4000 characters."

logger = logging.getLogger("devassist.websocket")


@router.websocket("/ws/chat")
async def chat_websocket(
    websocket: WebSocket,
    session_id: str | None = Query(default=None),
) -> None:
    state: AppState = websocket.app.state.devassist

    # Origin restriction (NFR-01): CORS does not cover WebSocket upgrades, so
    # the allowed-origins policy is enforced here as well. A missing Origin
    # header means a non-browser client (tests, scripts) and is allowed; a
    # browser always sends Origin. Rejection uses accept-then-close so the
    # reason code is observable (same rationale as 4404 below).
    origin = websocket.headers.get("origin")
    if origin and not state.settings.is_origin_allowed(origin):
        await websocket.accept()
        await websocket.close(code=WS_FORBIDDEN_ORIGIN_CODE, reason="Origin not allowed")
        return

    # Reject unknown/malformed sessions with the documented close code 4404.
    # (Accept-then-close: a pre-accept close surfaces as an opaque HTTP 403 and
    # browsers could never observe the reason code.)
    if not state.session_service.exists(session_id):
        await websocket.accept()
        await websocket.close(code=WS_UNKNOWN_SESSION_CODE, reason="Unknown session")
        return
    session = state.session_service.get(str(session_id))
    sid = session.session_id

    await websocket.accept()
    logger.debug("WebSocket connected (session=%s)", sid)
    try:
        while True:
            raw = await websocket.receive_text()
            await _handle_message(websocket, state, sid, raw)
    except WebSocketDisconnect:
        logger.debug("WebSocket disconnected (session=%s)", sid)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Unhandled WebSocket error (session=%s)", sid)
        try:
            await websocket.close(code=1011, reason="Internal error")
        except RuntimeError:  # already closed
            pass


async def _handle_message(
    websocket: WebSocket, state: AppState, session_id: str, raw: str
) -> None:
    """Run one full generation cycle (context → prompt → stream → terminal).

    Everything after payload validation runs inside one guard so that *any*
    request which keeps its connection open reaches a terminal ``error`` or
    ``done`` event (FR-63) — including the case where the session was deleted
    while this connection was open.
    """
    try:
        payload = ChatMessageIn.model_validate_json(raw)
    except ValidationError as exc:
        if any(err.get("type") == "string_too_long" for err in exc.errors()):
            await _send(websocket, error_event(MESSAGE_TOO_LONG_HINT))
        else:
            await _send(websocket, error_event(INVALID_MESSAGE_HINT))
        return
    except ValueError:
        await _send(websocket, error_event(INVALID_MESSAGE_HINT))
        return

    question = payload.message
    generated: list[str] = []
    terminal_sent = False
    try:
        # Session bookkeeping first: if the session disappeared mid-connection
        # this raises a typed DevAssistError, caught below, and the client
        # receives a terminal error event instead of a raw connection close.
        # On retry, the original user message is already in history — not
        # re-recorded (no duplicate user message).
        if not payload.retry:
            state.session_service.add_message(session_id, "user", question)
        await _send(websocket, started_event())

        chunks = await _retrieve_context(state, session_id, question)
        messages = state.build_prompt(question, chunks)

        # Additive `sources` event: which retrieved excerpts were actually
        # passed to the model. Empty ⇒ not document-grounded; nothing invented.
        await _send(websocket, sources_event([_source_dict(c) for c in chunks]))

        async for token in state.llm_service.stream(messages):
            generated.append(token)
            await _send(websocket, token_event(token))
        # Record the assistant message BEFORE the terminal event; `done` is
        # last so nothing can emit a second terminal after it.
        state.session_service.add_message(session_id, "assistant", "".join(generated))
        await _send(websocket, done_event())
        terminal_sent = True
    except WebSocketDisconnect:
        raise  # client left mid-generation: stop, no terminal event needed
    except asyncio.CancelledError:
        raise
    except LLMError as exc:
        logger.warning("LLM error (session=%s, code=%s)", session_id, exc.code)
        if not terminal_sent:
            await _safe_error(websocket, exc.message)
            terminal_sent = True
    except DevAssistError as exc:
        logger.warning("Generation error (session=%s, code=%s)", session_id, exc.code)
        if not terminal_sent:
            await _safe_error(websocket, exc.message)
            terminal_sent = True
    except Exception:
        logger.exception("Unexpected generation failure (session=%s)", session_id)
        if not terminal_sent:
            await _safe_error(websocket, GENERIC_GENERATION_ERROR)
            terminal_sent = True


async def _retrieve_context(
    state: AppState, session_id: str, question: str
) -> list[RetrievedChunk]:
    """Retrieve RAG context; on failure, degrade to a non-RAG answer (logged)."""
    try:
        return await asyncio.to_thread(state.retrieval_service.retrieve, session_id, question)
    except Exception:
        logger.warning(
            "Retrieval failed (session=%s); answering without RAG context",
            session_id,
            exc_info=True,
        )
        return []


async def _send(websocket: WebSocket, payload: dict) -> None:
    await websocket.send_text(json.dumps(payload, ensure_ascii=False))


def _source_dict(chunk: RetrievedChunk) -> dict:
    """Safe source view (own content, no secrets)."""
    return {
        "filename": chunk.filename,
        "chunk_index": chunk.chunk_index,
        "excerpt": chunk.text,
        "score": chunk.score,
    }


async def _safe_error(websocket: WebSocket, message: str) -> None:
    """Send a terminal error event; never raise out if the socket is gone."""
    try:
        await _send(websocket, error_event(message))
    except Exception:
        pass
