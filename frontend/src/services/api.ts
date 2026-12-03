
/** Typed HTTP client for the DevAssist backend (native fetch, no SDK). */

import type { ProviderStatus, SessionResponse, UploadResponse } from '../types'

// Same-origin by default: empty base => relative paths => Vite dev proxy
// forwards to FastAPI (no CORS). No `/api` prefix is added. A trailing slash
// is trimmed. Set VITE_API_BASE_URL only to call a backend origin directly.
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '')

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(message: string, status: number, code = 'unknown_error') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

interface ErrorBody {
  detail?: string
  code?: string
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response

  try {
    response = await fetch(`${API_BASE}${path}`, init)
  } catch {
    throw new ApiError(
      'Could not reach the server. Is the backend running?',
      0,
      'network_error',
    )
  }

  const body: unknown = await response.json().catch(() => ({}))

  if (!response.ok) {
    const error = (body ?? {}) as ErrorBody
    throw new ApiError(
      error.detail ?? 'The request failed.',
      response.status,
      error.code,
    )
  }

  return body as T
}

export async function createSession(): Promise<SessionResponse> {
  return request<SessionResponse>('/sessions', { method: 'POST' })
}

/** Safe provider status (no secrets). Backend connectivity = this resolves. */
export async function getProviderStatus(): Promise<ProviderStatus> {
  return request<ProviderStatus>('/status')
}

export async function uploadDocument(
  file: File,
  sessionId: string,
): Promise<UploadResponse> {
  const form = new FormData()
  form.append('file', file, file.name)
  form.append('session_id', sessionId)

  return request<UploadResponse>('/upload', {
    method: 'POST',
    body: form,
  })
}

/** Additive: list indexed documents for a session (real backend data). */
export async function listDocuments(sessionId?: string): Promise<{ documents: unknown[]; count: number }> {
  const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''
  return request<{ documents: unknown[]; count: number }>(`/documents${qs}`)
}

/** Delete a session (clears its documents/vectors server-side). */
export async function deleteSession(sessionId: string): Promise<void> {
  await request<{ status: string }>(
    `/sessions/${encodeURIComponent(sessionId)}`,
    { method: 'DELETE' },
  )
}

export async function deleteDocument(
  documentId: string,
  sessionId: string,
): Promise<void> {
  await request<{ status: string }>(
    `/documents/${encodeURIComponent(documentId)}?session_id=${encodeURIComponent(sessionId)}`,
    { method: 'DELETE' },
  )
}

/** WebSocket endpoint for the given session. */
export function websocketUrl(sessionId: string): string {
  if (API_BASE) {
    const base = new URL(API_BASE, window.location.origin)
    const protocol = base.protocol === 'https:' ? 'wss:' : 'ws:'

    return `${protocol}//${base.host}/ws/chat?session_id=${encodeURIComponent(sessionId)}`
  }

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'

  return `${protocol}//${window.location.host}/ws/chat?session_id=${encodeURIComponent(sessionId)}`
}

