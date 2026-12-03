"""Shared pytest fixtures.

External AI is always mocked here: no test ever makes a paid Groq call.
"""

from __future__ import annotations

import io
import os
import uuid

import pytest
from fastapi.testclient import TestClient

# Force mock mode for the whole test session BEFORE importing app.main —
# `app.main` builds a module-level `app = create_app()` at import time, so
# setting env here guarantees test isolation "even if a developer's local
# .env configures the live provider" (process env beats `.env` in pydantic).
os.environ["LLM_PROVIDER"] = "mock"
os.environ.setdefault("APP_ENV", "test")

from app.core.config import Settings
from app.core.state import AppState
from app.main import create_app
from app.services.llm_service import MockLLMService


def make_settings(**overrides) -> Settings:
    """Build isolated settings that ignore any local .env file."""
    values: dict = {"llm_provider": "mock", "_env_file": None}
    values.update(overrides)
    return Settings(**values)


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf_with_text(text: str | list[str], pages: int = 1) -> bytes:
    """Generate a small, valid PDF (no third-party PDF *writer* dependency).

    ``text`` may be a string (repeated on ``pages`` pages) or a list of
    per-page strings. Reading is done by the production extractor (pypdf).
    """
    if isinstance(text, list):
        page_texts = list(text)
        pages = len(page_texts)
    else:
        page_texts = [text] * pages
    page_obj_nums = [3 + i for i in range(pages)]
    kids = " ".join(f"{n} 0 R" for n in page_obj_nums)
    font_num = 3 + pages
    content_nums = [font_num + 1 + i for i in range(pages)]
    def _stream(t: str) -> bytes:
        return f"BT /F1 12 Tf 72 720 Td ({_escape_pdf_text(t)}) Tj ET".encode()

    objs: list[tuple[int, bytes]] = [(1, b"<< /Type /Catalog /Pages 2 0 R >>")]
    objs.append((2, f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode()))
    for i, pnum in enumerate(page_obj_nums):
        objs.append(
            (
                pnum,
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 {font_num} 0 R >> >> "
                    f"/Contents {content_nums[i]} 0 R >>"
                ).encode(),
            )
        )
    objs.append((font_num, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"))
    for i, cnum in enumerate(content_nums):
        stream_txt = _stream(page_texts[i])
        objs.append((cnum, f"<< /Length {len(stream_txt)} >>".encode() + b"stream\n" + stream_txt + b"\nendstream"))

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    objs.sort(key=lambda o: o[0])
    for num, body in objs:
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    total = max(offsets) + 1
    out += f"xref\n0 {total}\n".encode() + b"0000000000 65535 f \n"
    for n in range(1, total):
        out += f"{offsets.get(n, 0):010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {total} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode()
    return bytes(out)



@pytest.fixture()
def settings() -> Settings:
    return make_settings()


@pytest.fixture()
def llm() -> MockLLMService:
    return MockLLMService()


@pytest.fixture()
def app(settings: Settings, llm: MockLLMService):
    return create_app(settings, llm_service=llm)


@pytest.fixture()
def client(app) -> TestClient:
    return TestClient(app, raise_server_exceptions=True)


@pytest.fixture()
def state(app) -> AppState:
    return app.state.devassist


@pytest.fixture()
def session_id(client: TestClient) -> str:
    response = client.post("/sessions")
    assert response.status_code == 201
    return response.json()["session_id"]


@pytest.fixture()
def other_session_id(client: TestClient) -> str:
    response = client.post("/sessions")
    assert response.status_code == 201
    return response.json()["session_id"]


def upload(
    client: TestClient,
    session_id: str,
    filename: str,
    content: bytes,
    content_type: str = "application/octet-stream",
):
    """POST a file to /upload with the given session."""
    return client.post(
        "/upload",
        files={"file": (filename, content, content_type)},
        data={"session_id": session_id},
    )


def new_uuid() -> str:
    return str(uuid.uuid4())


def pdf_bytes(text: str, pages: int = 1) -> bytes:
    return make_pdf_with_text(text, pages)


def file_stream(data: bytes) -> io.BytesIO:
    return io.BytesIO(data)
