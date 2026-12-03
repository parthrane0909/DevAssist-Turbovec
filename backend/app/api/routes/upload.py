"""Document upload and deletion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, Request, UploadFile

from app.api.routes.sessions import get_state
from app.core.exceptions import DocumentNotFoundError
from app.schemas.upload import DeleteDocumentResponse, UploadResponse
from app.utils.file_validation import (
    normalize_filename,
    validate_content,
    validate_extension,
    validate_payload,
)

router = APIRouter()


@router.post("/upload", response_model=UploadResponse, tags=["documents"])
async def upload_document(
    request: Request,
    file: UploadFile = File(..., description="PDF, TXT or Markdown file"),
    session_id: str | None = Form(default=None, description="UUID of an existing session; omit for default session"),
) -> UploadResponse:
    """Validate, extract, chunk, embed and index one uploaded document."""
    state = get_state(request)
    session = _resolve_session(state, session_id)
    max_bytes = state.settings.max_file_size_bytes

    # Cheap checks first so a bad file never gets fully buffered.
    filename = normalize_filename(file.filename)
    validate_extension(filename)

    data = await file.read(max_bytes + 1)
    try:
        validate_payload(data, max_bytes)
        validate_content(filename, data)
        result = await state.document_service.process_upload(session.session_id, filename, data)
    finally:
        await file.close()

    return UploadResponse(
        status="success",
        chunks_processed=result.chunks_processed,
        filename=result.filename,
        document_id=result.document_id,
    )


def _resolve_session(state, session_id: str | None):
    """Optional session_id: omitted -> default session; provided -> must exist."""
    if session_id is None or session_id.strip() == "":
        return state.session_service.get_or_create_default()
    return state.session_service.get(session_id)


@router.get("/documents", tags=["documents"])
async def list_documents(
    request: Request,
    session_id: str | None = Query(default=None, description="Owning session UUID; omit for default"),
):
    """Additive (FR-047): indexed documents/files from the vector store file list."""
    state = get_state(request)
    key = None
    if session_id is not None and session_id.strip() != "":
        key = state.session_service.get(session_id).session_id
    files = state.vector_service.get_file_list(key)
    return {"documents": files, "count": len(files)}


@router.delete("/documents/{document_id}", response_model=DeleteDocumentResponse, tags=["documents"])
async def delete_document(
    document_id: str,
    request: Request,
    session_id: str = Query(..., description="Owning session UUID"),
) -> DeleteDocumentResponse:
    """Remove a document's metadata, chunks and vectors."""
    state = get_state(request)
    session = state.session_service.get(session_id)
    document = state.document_repository.get_document(session.session_id, document_id)
    if document is None:
        raise DocumentNotFoundError()
    state.document_repository.remove_document(session.session_id, document_id)
    state.vector_service.remove_document(session.session_id, document_id)
    return DeleteDocumentResponse(status="deleted", document_id=document_id)
