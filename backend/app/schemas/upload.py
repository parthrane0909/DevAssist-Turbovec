"""Request/response schemas for HTTP routes."""

from __future__ import annotations

from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    status: str = "success"
    chunks_processed: int = Field(ge=0)
    filename: str
    document_id: str


class DeleteDocumentResponse(BaseModel):
    status: str = "deleted"
    document_id: str


class SessionResponse(BaseModel):
    session_id: str


class DeleteSessionResponse(BaseModel):
    status: str = "deleted"
    session_id: str


class HealthResponse(BaseModel):
    status: str = "ok"
