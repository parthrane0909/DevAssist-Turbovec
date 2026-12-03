/** Document upload/delete with per-file status tracking. */

import { ApiError, deleteDocument, uploadDocument } from '../services/api'
import { useChatStore } from '../stores/chatStore'

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Upload failed. Please try again.'
}

export function useDocuments() {
  const chat = useChatStore()

  async function uploadFiles(files: FileList | File[]): Promise<void> {
    const list = Array.from(files)
    if (list.length === 0) return
    if (!chat.sessionId) {
      chat.setError('No active session — refresh the page to start one.')
      return
    }

    for (const file of list) {
      chat.upsertUploadStatus({ filename: file.name, state: 'uploading' })
      try {
        const result = await uploadDocument(file, chat.sessionId)
        chat.upsertUploadStatus({
          filename: result.filename,
          state: 'success',
          chunks: result.chunks_processed,
        })
        chat.addDocument({
          documentId: result.document_id,
          filename: result.filename,
          chunksProcessed: result.chunks_processed,
          uploadedAt: Date.now(),
        })
      } catch (error) {
        chat.upsertUploadStatus({
          filename: file.name,
          state: 'error',
          error: errorMessage(error),
        })
      }
    }
  }

  async function removeDocument(documentId: string): Promise<void> {
    if (!chat.sessionId) return
    try {
      await deleteDocument(documentId, chat.sessionId)
      chat.removeDocument(documentId)
    } catch (error) {
      chat.setError(errorMessage(error))
    }
  }

  return { uploadFiles, removeDocument }
}
