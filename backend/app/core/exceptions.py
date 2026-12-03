"""Typed application exceptions and their HTTP mapping.

Every exception carries a user-safe message. Internal details stay in logs;
secrets and stack traces are never included in messages.
"""

from __future__ import annotations

RATE_LIMIT_MESSAGE = "Traffic is high. Please wait 10 seconds before asking again."
GENERIC_GENERATION_ERROR = "An error occurred while generating your response."
INTERNAL_ERROR_MESSAGE = "An unexpected internal error occurred."


class DevAssistError(Exception):
    """Base class for all errors that may be surfaced to API clients."""

    status_code: int = 500
    code: str = "internal_error"
    default_message: str = INTERNAL_ERROR_MESSAGE

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


# --- Configuration ---------------------------------------------------------


class ConfigurationError(DevAssistError):
    """Invalid/missing configuration. Raised at startup, never sent to clients."""

    status_code = 500
    code = "configuration_error"
    default_message = "The server is misconfigured."


# --- Sessions --------------------------------------------------------------


class InvalidSessionError(DevAssistError):
    # FR-20: "invalid/unknown session (404)" — both cases map to 404.
    status_code = 404
    code = "invalid_session_id"
    default_message = "The provided session_id is not a valid UUID."


class SessionNotFoundError(DevAssistError):
    status_code = 404
    code = "session_not_found"
    default_message = "Session not found. Create a session before uploading or chatting."


class DocumentNotFoundError(DevAssistError):
    status_code = 404
    code = "document_not_found"
    default_message = "No document found for this session."


# --- Upload validation -----------------------------------------------------


class InvalidFilenameError(DevAssistError):
    status_code = 400
    code = "invalid_filename"
    default_message = "A valid filename is required."


class EmptyFileError(DevAssistError):
    status_code = 400
    code = "empty_file"
    default_message = "The uploaded file is empty."


class UnsupportedFileTypeError(DevAssistError):
    status_code = 415
    code = "unsupported_file_type"
    default_message = "Unsupported file type. Allowed formats: .pdf, .txt, .md"


class FileTooLargeError(DevAssistError):
    status_code = 413
    code = "file_too_large"
    default_message = "The uploaded file exceeds the maximum allowed size."


class InvalidFileContentError(DevAssistError):
    status_code = 422
    code = "invalid_file_content"
    default_message = "The file content is invalid or could not be decoded."


class ExtractionError(DevAssistError):
    status_code = 422
    code = "extraction_failed"
    default_message = "Text could not be extracted from the file."


class EmptyDocumentError(DevAssistError):
    status_code = 422
    code = "no_extractable_text"
    default_message = "The document contains no extractable text."


class EmbeddingError(DevAssistError):
    status_code = 500
    code = "embedding_failed"
    default_message = "Embeddings could not be generated for the document."


class VectorStoreError(DevAssistError):
    status_code = 500
    code = "vector_store_failed"
    default_message = "The vector store could not complete the operation."


# --- LLM provider ----------------------------------------------------------


class LLMError(DevAssistError):
    """Base class for LLM provider failures surfaced over the WebSocket."""

    status_code = 502
    code = "llm_error"
    default_message = GENERIC_GENERATION_ERROR


class LLMRateLimitError(LLMError):
    status_code = 429
    code = "rate_limited"
    default_message = RATE_LIMIT_MESSAGE


class LLMAuthenticationError(LLMError):
    status_code = 502
    code = "llm_authentication_failed"
    # No secrets; tells the operator where to look without echoing any value.
    default_message = "Groq authentication failed. Check your API key."


class LLMTimeoutError(LLMError):
    status_code = 504
    code = "llm_timeout"
    default_message = "The AI provider took too long to respond."


class LLMUnavailableError(LLMError):
    status_code = 502
    code = "llm_unavailable"
    default_message = "The AI provider is temporarily unavailable. Please try again."


class LLMNetworkError(LLMUnavailableError):
    """Could not reach the provider (connection failure), vs provider 5xx.

    Subclass of :class:`LLMUnavailableError` so existing handling is preserved,
    while diagnostics can distinguish network failure from provider outage.
    """

    status_code = 502
    code = "llm_network"
    default_message = "Unable to reach the AI provider. Check your connection."


class LLMInvalidRequestError(LLMError):
    status_code = 400
    code = "llm_invalid_request"
    default_message = "The configured Groq model or request is invalid."
