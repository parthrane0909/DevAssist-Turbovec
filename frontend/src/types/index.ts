/** Shared frontend types mirroring the backend API/WebSocket contracts. */

export type ConnectionStatus = 'idle' | 'connecting' | 'open' | 'closed' | 'error'

export type MessageRole = 'user' | 'assistant'

export type MessageStatus = 'complete' | 'streaming' | 'error'

export interface ChatMessage {
  id: string
  role: MessageRole
  content: string
  status: MessageStatus
  createdAt: number
}

export interface UploadedDocument {
  documentId: string
  filename: string
  chunksProcessed: number
  uploadedAt: number
}

export type UploadState = 'uploading' | 'success' | 'error'

export interface UploadStatus {
  filename: string
  state: UploadState
  chunks?: number
  error?: string
}

export interface UploadResponse {
  status: string
  chunks_processed: number
  filename: string
  document_id: string
}

export interface SessionResponse {
  session_id: string
}

/** Safe, secret-free provider status from `GET /status`. */
export interface ProviderStatus {
  backend: string
  provider: string // "groq" | "mock"
  provider_initialized: boolean // client constructed; NOT proof Groq is reachable
  mock: boolean
  model?: string | null // configured model name (not a secret)
}

/** Events emitted by the backend WebSocket protocol. */
export interface RetrievedSource {
  filename: string
  chunk_index: number
  excerpt: string
  score: number
}

export interface ServerEvent {
  token?: string
  status?: 'started' | 'streaming' | 'done' | 'error' | 'sources'
  message?: string
  error?: string
  sources?: RetrievedSource[]
  grounded?: boolean
}
