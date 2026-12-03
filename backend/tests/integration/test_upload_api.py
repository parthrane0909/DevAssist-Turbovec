"""Integration: document upload pipeline and error mapping
(FR-10..FR-20, AC-03, AC-04, AC-07/AC-08 partially)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from tests.conftest import pdf_bytes, upload

MD_CONTENT = (
    "# DevAssist Notes\n\n"
    "The retrieval layer uses TurboVec cosine similarity with a top_k of 3.\n\n"
    "```python\nretrieve(query, k=3)\n```\n"
)
TXT_CONTENT = (
    "Concurrency checklist: use asyncio locks around shared state.\n"
    "WebSockets need explicit heartbeat handling every 30 seconds.\n"
) * 20  # ~2 KB → multiple chunks


class TestSuccessfulUploads:
    def test_txt_upload_returns_documented_fields(
        self, client: TestClient, session_id: str
    ):
        response = upload(client, session_id, "notes.txt", TXT_CONTENT.encode())
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "success"
        assert payload["filename"] == "notes.txt"
        assert payload["chunks_processed"] >= 1
        assert isinstance(payload["chunks_processed"], int)
        assert uuid.UUID(payload["document_id"])  # additive field

    def test_chunk_count_matches_chunking_rules(self, client: TestClient, session_id: str):
        content = ("A" * 499 + "\n") * 10  # 5000 chars → multiple 500/50 chunks
        response = upload(client, session_id, "big.txt", content.encode())
        assert response.status_code == 200
        payload = response.json()
        assert payload["chunks_processed"] >= 10

    def test_markdown_upload(self, client: TestClient, session_id: str):
        response = upload(client, session_id, "spec.md", MD_CONTENT.encode(), "text/markdown")
        assert response.status_code == 200
        assert response.json()["filename"] == "spec.md"

    def test_pdf_upload(self, client: TestClient, session_id: str):
        response = upload(
            client, session_id, "docs.pdf", pdf_bytes("PDF content about rate limits"),
            "application/pdf",
        )
        assert response.status_code == 200
        assert response.json()["status"] == "success"

    def test_upload_indexes_vectors_for_the_session(
        self, client: TestClient, state, session_id: str
    ):
        response = upload(client, session_id, "notes.txt", TXT_CONTENT.encode())
        chunks_processed = response.json()["chunks_processed"]
        assert state.vector_service.count(session_id) == chunks_processed
        assert state.document_repository.count_chunks(session_id) == chunks_processed

    def test_upload_feeds_retrieval(self, client: TestClient, state, session_id: str):
        upload(client, session_id, "spec.md", MD_CONTENT.encode())
        results = state.retrieval_service.retrieve(session_id, "TurboVec cosine top_k")
        assert results, "expected retrieved chunks from the uploaded document"
        assert "TurboVec" in results[0].text
        assert results[0].filename == "spec.md"
        assert len(results) <= 3  # documented maximum


class TestUploadRejections:
    def test_unsupported_extension_415(self, client: TestClient, session_id: str):
        response = upload(client, session_id, "payload.csv", b"a,b,c")
        assert response.status_code == 415
        assert response.json()["code"] == "unsupported_file_type"

    def test_oversized_file_413(self, client: TestClient, session_id: str):
        oversize = b"x" * (5 * 1024 * 1024 + 1)
        response = upload(client, session_id, "huge.txt", oversize)
        assert response.status_code == 413
        assert response.json()["code"] == "file_too_large"

    def test_empty_file_400(self, client: TestClient, session_id: str):
        response = upload(client, session_id, "empty.txt", b"")
        assert response.status_code == 400
        assert response.json()["code"] == "empty_file"

    def test_malformed_pdf_422(self, client: TestClient, session_id: str):
        response = upload(client, session_id, "broken.pdf", b"%PDF-1.7 garbage", "application/pdf")
        assert response.status_code == 422
        assert response.json()["code"] == "extraction_failed"

    def test_non_utf8_text_422(self, client: TestClient, session_id: str):
        response = upload(client, session_id, "weird.txt", b"\xff\xfe\x00\x01")
        assert response.status_code == 422
        assert response.json()["code"] == "invalid_file_content"

    def test_blank_text_document_422(self, client: TestClient, session_id: str):
        response = upload(client, session_id, "blank.txt", b"   \n  \t")
        assert response.status_code == 422
        assert response.json()["code"] == "no_extractable_text"

    def test_unknown_session_404(self, client: TestClient):
        response = upload(client, str(uuid.uuid4()), "notes.txt", b"hello")
        assert response.status_code == 404
        assert response.json()["code"] == "session_not_found"

    def test_malformed_session_404_per_fr20(self, client: TestClient):
        # FR-20 groups invalid and unknown sessions under 404.
        response = upload(client, "not-a-uuid", "notes.txt", b"hello")
        assert response.status_code == 404
        assert response.json()["code"] == "invalid_session_id"

    def test_over_cap_extracted_text_returns_422(self, client: TestClient, session_id: str, monkeypatch):
        """Audit regression C6 (FR-13): extraction failure due to the output cap
        maps to a typed 422, leaving no stale state."""
        from app.services import extraction_service

        monkeypatch.setattr(extraction_service, "MAX_EXTRACTED_TEXT_CHARS", 10)
        response = upload(client, session_id, "big.txt", b"01234567890123456789", "text/plain")
        assert response.status_code == 422
        assert response.json()["code"] == "extraction_failed"

    def test_failed_upload_leaves_no_stale_state(
        self, client: TestClient, state, session_id: str
    ):
        upload(client, session_id, "broken.pdf", b"%PDF-1.7 garbage")
        assert state.document_repository.has_documents(session_id) is False
        assert state.vector_service.count(session_id) == 0


class TestDocumentDeletion:
    def test_delete_document_removes_metadata_and_vectors(
        self, client: TestClient, state, session_id: str
    ):
        payload = upload(client, session_id, "notes.txt", TXT_CONTENT.encode()).json()
        document_id = payload["document_id"]
        assert state.vector_service.count(session_id) > 0

        response = client.delete(f"/documents/{document_id}?session_id={session_id}")
        assert response.status_code == 200
        assert response.json() == {"status": "deleted", "document_id": document_id}
        assert state.document_repository.has_documents(session_id) is False
        assert state.vector_service.count(session_id) == 0

    def test_delete_unknown_document_404(self, client: TestClient, session_id: str):
        response = client.delete(f"/documents/{uuid.uuid4()}?session_id={session_id}")
        assert response.status_code == 404
        assert response.json()["code"] == "document_not_found"

    def test_document_cannot_be_deleted_from_another_session(
        self, client: TestClient, session_id: str, other_session_id: str
    ):
        payload = upload(client, session_id, "notes.txt", TXT_CONTENT.encode()).json()
        document_id = payload["document_id"]
        response = client.delete(f"/documents/{document_id}?session_id={other_session_id}")
        assert response.status_code == 404
        # owner still has it
        assert client.delete(
            f"/documents/{document_id}?session_id={session_id}"
        ).status_code == 200


class TestSessionIsolation:
    def test_retrieval_never_crosses_sessions(
        self, client: TestClient, state, session_id: str, other_session_id: str
    ):
        upload(client, session_id, "spec.md", MD_CONTENT.encode())
        # owner retrieves its own content…
        assert state.retrieval_service.retrieve(session_id, "TurboVec top_k")
        # …while the other session sees nothing.
        assert state.retrieval_service.retrieve(other_session_id, "TurboVec top_k") == []
