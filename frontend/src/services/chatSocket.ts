/**
 * WebSocket lifecycle for `/ws/chat`.
 *
 * State machine:
 *   idle → connecting → open → generating → open
 *                       ↓         ↓
 *                    closed/error (reconnect only when idle & safe)
 *
 * Safety rules:
 *  - never re-send an in-flight message after reconnecting (no duplicates)
 *  - always clear the generating flag on close/error (no stuck UI)
 *  - bounded reconnect attempts (3) with increasing delay; the budget resets
 *    only when a real server event arrives (proof the session is alive) —
 *    never on a bare `open`, because the server accepts the handshake before
 *    validating the session (accept-then-close) and resetting there would
 *    loop forever against a dead session
 *  - close codes 4403/4404 are fatal (retrying cannot succeed): surface an
 *    actionable error instead of reconnecting
 */

import { useChatStore } from '../stores/chatStore'
import type { ServerEvent } from '../types'
import { websocketUrl } from './api'

const MAX_RECONNECT_ATTEMPTS = 3
/** Server rejected the Origin during the WS handshake (NFR-01). */
const WS_ORIGIN_REJECTED = 4403
/** Server no longer knows the session (restart / deleted session). */
const WS_UNKNOWN_SESSION = 4404

let socket: WebSocket | null = null
let manuallyClosed = false
let reconnectAttempts = 0
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let pendingMessageId: string | null = null

function store() {
  return useChatStore()
}

function clearReconnectTimer(): void {
  if (reconnectTimer !== null) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
}

/** Open (or reuse) the chat socket for a session. */
export function connect(sessionId: string): void {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
    return
  }
  clearReconnectTimer()
  manuallyClosed = false
  const chat = store()
  chat.connection = 'connecting'

  socket = new WebSocket(websocketUrl(sessionId))

  socket.onopen = () => {
    chat.connection = 'open'
    // Deliberately no `reconnectAttempts = 0` here: the server accepts the
    // handshake before it validates the session, so a reset on open would
    // re-arm the budget on every accept-then-close and loop forever. The
    // budget resets in handleServerEvent once a real event arrives.
  }

  socket.onmessage = (event: MessageEvent<string>) => {
    handleServerEvent(event.data)
  }

  socket.onerror = () => {
    chat.connection = 'error'
  }

  socket.onclose = (event: CloseEvent) => {
    socket = null
    const wasGenerating = chat.generating
    if (chat.connection !== 'error') {
      chat.connection = 'closed'
    }

    // Never leave the interface stuck in a generating state.
    if (wasGenerating) {
      chat.setGenerating(false)
      if (pendingMessageId) {
        chat.finishMessage(pendingMessageId, 'error')
        pendingMessageId = null
      }
      chat.setError('The connection was lost while generating a response.')
    }

    // Fatal application close codes: the server rejected us (bad origin) or
    // no longer knows the session (backend restart / deleted session).
    // Reconnecting can never succeed — tell the user what to do instead.
    if (event.code === WS_ORIGIN_REJECTED || event.code === WS_UNKNOWN_SESSION) {
      chat.setError(
        event.code === WS_UNKNOWN_SESSION
          ? 'Your session is no longer available. Refresh the page to start a new session.'
          : 'Connection refused: this page is not allowed by the server. Check ALLOWED_ORIGINS and reload.',
      )
      return
    }

    // Reconnect only when safe (idle) and necessary (not user-initiated).
    if (!manuallyClosed && !wasGenerating && reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
      reconnectAttempts += 1
      const delayMs = 500 * reconnectAttempts
      reconnectTimer = setTimeout(() => connect(sessionId), delayMs)
    }
  }
}

function handleServerEvent(raw: string): void {
  const chat = store()
  let payload: ServerEvent
  try {
    payload = JSON.parse(raw) as ServerEvent
  } catch {
    chat.setError('Received an invalid response from the server.')
    return
  }

  // Any parseable server event proves the session and server are alive —
  // this is the only place the reconnect budget resets (see header comment).
  reconnectAttempts = 0

  switch (payload.status) {
    case 'started':
      break
    case 'sources':
      // additive event; real retrieved sources only; absence ⇒ not grounded
      chat.setSources(payload.sources ?? [], payload.grounded ?? false)
      break
    case 'streaming':
      if (payload.token && pendingMessageId) {
        chat.appendToken(pendingMessageId, payload.token)
      }
      break
    case 'done':
      if (pendingMessageId) {
        chat.finishMessage(pendingMessageId, 'complete')
        pendingMessageId = null
      }
      chat.setGenerating(false)
      chat.setRetrying(null)
      break
    case 'error': {
      const message = payload.message ?? payload.error ?? 'An error occurred while generating your response.'
      if (pendingMessageId) {
        chat.finishMessage(pendingMessageId, 'error')
        pendingMessageId = null
      }
      chat.setGenerating(false)
      chat.setRetrying(null)
      // Application-level generation error ≠ socket failure. If the underlying
      // socket is still open, keep WebSocket state connected; per-message
      // generation state is separate (FR/Phase 3). A subsequent message can
      // be sent without reconnecting.
      if (socket && socket.readyState === WebSocket.OPEN) chat.connection = 'open'
      chat.setError(message)
      break
    }
    default:
      // Lenient fallback: accept a bare token event without a status field.
      if (payload.token && pendingMessageId) {
        chat.appendToken(pendingMessageId, payload.token)
      }
      break
  }
}

/**
 * Send one user question. Returns false (and surfaces an error) when the
 * socket is not open — the caller never sends twice for one question.
 */
export function sendChatMessage(text: string): boolean {
  const chat = store()
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    chat.setError('Not connected to the server. Please wait for the connection.')
    return false
  }

  chat.clearError()
  chat.clearSources()
  chat.appendUserMessage(text)
  const pending = chat.appendPendingAssistant()
  pendingMessageId = pending.id
  chat.setGenerating(true)

  try {
    socket.send(JSON.stringify({ message: text }))
  } catch {
    chat.finishMessage(pending.id, 'error')
    pendingMessageId = null
    chat.setGenerating(false)
    chat.setError('The message could not be sent.')
    return false
  }
  return true
}

/**
 * Retry a failed assistant message (Phase 5).
 * - retries the original user message; session preserved; socket reused if open
 * - does NOT duplicate the original user message locally or server-side
 *   (additive `retry` flag tells the backend not to re-record it)
 * - does NOT duplicate a successful assistant message (failed bubble replaced)
 * - disabled while another generation is active; clearly indicates progress
 */
export function retryMessage(failedAssistantId: string): boolean {
  const chat = store()
  if (chat.generating) return false
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    chat.setError('Not connected to the server. Please wait for the connection.')
    return false
  }

  const idx = chat.messages.findIndex((m) => m.id === failedAssistantId)
  const failed = idx >= 0 ? chat.messages[idx] : null
  if (!failed || failed.role !== 'assistant') return false

  // original user message preceding the failed assistant (retry target)
  let originalText: string | null = null
  for (let i = idx - 1; i >= 0; i--) {
    if (chat.messages[i].role === 'user') {
      originalText = chat.messages[i].content
      break
    }
  }
  if (!originalText) return false

  chat.removeMessage(failedAssistantId) // replace failed bubble; keep the user message
  chat.clearError()
  chat.clearSources()
  const pending = chat.appendPendingAssistant()
  pendingMessageId = pending.id
  chat.setGenerating(true)
  chat.setRetrying(pending.id) // clearly indicate retry progress

  try {
    socket.send(JSON.stringify({ message: originalText, retry: true }))
  } catch {
    chat.finishMessage(pending.id, 'error')
    pendingMessageId = null
    chat.setGenerating(false)
    chat.setRetrying(null)
    chat.setError('The message could not be sent.')
    return false
  }
  return true
}

/** Close the socket without triggering reconnection. */
export function disconnect(): void {
  manuallyClosed = true
  clearReconnectTimer()
  if (socket) {
    socket.close()
    socket = null
  }
}

/** Reset module-level state — test helper, never used by the UI. */
export function resetSocketForTests(): void {
  disconnect()
  manuallyClosed = false
  reconnectAttempts = 0
  pendingMessageId = null
}
