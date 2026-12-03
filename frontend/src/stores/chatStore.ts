/**
 * Central chat state: session, messages, connection, uploads.
 *
 * Lives in Pinia so the sidebar, chat window and socket service all observe
 * the same single source of truth. State is in-memory only — a page refresh
 * starts a fresh session (documented behaviour).
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import type {
  ChatMessage,
  ConnectionStatus,
  RetrievedSource,
  UploadedDocument,
  UploadStatus,
} from '../types'

let messageCounter = 0

function nextMessageId(): string {
  messageCounter += 1
  return `msg-${messageCounter}`
}

export const useChatStore = defineStore('chat', () => {
  // --- session ----------------------------------------------------------
  const sessionId = ref<string | null>(null)

  // --- conversation -----------------------------------------------------
  const messages = ref<ChatMessage[]>([])
  const generating = ref(false)
  const connection = ref<ConnectionStatus>('idle')
  const lastError = ref<string | null>(null)
  // per-message retry in progress (not a connection state)
  const retryingId = ref<string | null>(null)
  // layout
  const knowledgeOpen = ref(false)
  const contextOpen = ref(false)
  const sidebarOpen = ref(false) // mobile sidebar drawer
  // session history (frontend-only; real created sessions; no backend list API)
  const sessions = ref<{ id: string; title: string; messages: ChatMessage[] }[]>([])
  // sources retrieved for the latest response (real backend data; empty = not grounded)
  const sources = ref<RetrievedSource[]>([])
  const grounded = ref(false)

  // --- documents --------------------------------------------------------
  const documents = ref<UploadedDocument[]>([])
  const uploadStatuses = ref<UploadStatus[]>([])

  // --- provider observability (safe; no secrets) ------------------------
  // backend connected = `/status` responded; WS state is `connection`;
  // provider = selected provider; providerInitialized = client constructed
  // at startup (NOT proof Groq is reachable); providerMock = mock mode.
  const backendConnected = ref(false)
  const provider = ref<string>('unknown')
  const providerInitialized = ref(false)
  const providerMock = ref(false)
  const providerModel = ref<string | null>(null)

  const hasMessages = computed(() => messages.value.length > 0)
  const documentCount = computed(() => documents.value.length)

  // --- session actions --------------------------------------------------
  function setSession(id: string): void {
    sessionId.value = id
  }

  function setProviderStatus(status: {
    backendConnected: boolean
    provider: string
    providerInitialized: boolean
    mock: boolean
    model?: string | null
  }): void {
    backendConnected.value = status.backendConnected
    provider.value = status.provider
    providerInitialized.value = status.providerInitialized
    providerMock.value = status.mock
    providerModel.value = status.model ?? null
  }

  // --- message actions --------------------------------------------------
  function setRetrying(messageId: string | null): void {
    retryingId.value = messageId
  }

  function setSources(list: RetrievedSource[], isGrounded: boolean): void {
    sources.value = list
    grounded.value = isGrounded
  }

  function clearSources(): void {
    sources.value = []
    grounded.value = false
  }

  function toggleKnowledge(): void { knowledgeOpen.value = !knowledgeOpen.value }

  // --- session history (real sessions; title from first user message) ----
  function _titleFor(msgs: ChatMessage[]): string {
    const firstUser = msgs.find((m) => m.role === 'user')
    if (!firstUser) return 'New conversation'
    const t = firstUser.content.trim().replace(/\s+/g, ' ')
    return t.length > 60 ? t.slice(0, 60) + '…' : t
  }
  function _upsertSnapshot(id: string, msgs: ChatMessage[]): void {
    const title = _titleFor(msgs)
    const existing = sessions.value.find((x) => x.id === id)
    if (existing) { existing.messages = msgs.map((m) => ({ ...m })); existing.title = title }
    else sessions.value.push({ id, title, messages: msgs.map((m) => ({ ...m })) })
  }
  function syncActiveSnapshot(): void {
    if (sessionId.value) _upsertSnapshot(sessionId.value, messages.value)
  }
  function registerSession(id: string): void {
    _upsertSnapshot(id, [])
    syncActiveSnapshot()
  }
  function snapshotAndSwitch(id: string): string[] {
    syncActiveSnapshot()
    const target = sessions.value.find((x) => x.id === id)
    sessionId.value = id
    messages.value = target ? target.messages.map((m) => ({ ...m })) : []
    generating.value = false; retryingId.value = null; lastError.value = null; clearSources()
    return []
  }
  // prompt prefill for composer shortcuts (categories/toolbar)
  const draftPrefill = ref<string | null>(null)
  function prefill(text: string): void { draftPrefill.value = text }
  function clearPrefill(): void { draftPrefill.value = null }
  function toggleContext(): void { contextOpen.value = !contextOpen.value }
  function toggleSidebar(): void { sidebarOpen.value = !sidebarOpen.value }

  function resetForNewSession(id: string): void {
    sessionId.value = id
    messages.value = []
    generating.value = false
    retryingId.value = null
    lastError.value = null
    documents.value = []
    uploadStatuses.value = []
    clearSources()
  }
  function appendUserMessage(content: string): ChatMessage {
    const message: ChatMessage = {
      id: nextMessageId(),
      role: 'user',
      content,
      status: 'complete',
      createdAt: Date.now(),
    }
    messages.value.push(message)
    syncActiveSnapshot()
    return message
  }

  function appendPendingAssistant(): ChatMessage {
    const message: ChatMessage = {
      id: nextMessageId(),
      role: 'assistant',
      content: '',
      status: 'streaming',
      createdAt: Date.now(),
    }
    messages.value.push(message)
    syncActiveSnapshot()
    return message
  }

  function appendToken(messageId: string, token: string): void {
    const message = messages.value.find((item) => item.id === messageId)
    if (message && message.status === 'streaming') {
      message.content += token
      syncActiveSnapshot()
    }
  }

  function finishMessage(messageId: string, status: 'complete' | 'error'): void {
    const message = messages.value.find((item) => item.id === messageId)
    if (message) {
      message.status = status
    }
    if (retryingId.value === messageId) retryingId.value = null
    syncActiveSnapshot()
  }

  function setGenerating(value: boolean): void {
    generating.value = value
  }

  /** Remove a message locally (e.g. replace a failed assistant bubble on retry). */
  function removeMessage(messageId: string): void {
    messages.value = messages.value.filter((item) => item.id !== messageId)
    if (retryingId.value === messageId) retryingId.value = null
  }

  // --- error actions ----------------------------------------------------
  function setError(message: string): void {
    lastError.value = message
  }

  function clearError(): void {
    lastError.value = null
  }

  // --- upload actions ---------------------------------------------------
  function upsertUploadStatus(status: UploadStatus): void {
    const index = uploadStatuses.value.findIndex((item) => item.filename === status.filename)
    if (index === -1) {
      uploadStatuses.value.push(status)
    } else {
      uploadStatuses.value[index] = status
    }
  }

  function addDocument(document: UploadedDocument): void {
    documents.value.push(document)
  }

  function removeDocument(documentId: string): void {
    documents.value = documents.value.filter((item) => item.documentId !== documentId)
  }

  function clearUploadStatus(filename: string): void {
    uploadStatuses.value = uploadStatuses.value.filter((item) => item.filename !== filename)
  }

  return {
    // state
    sessionId,
    messages,
    generating,
    connection,
    lastError,
    retryingId,
    documents,
    uploadStatuses,
    // layout
    knowledgeOpen,
    contextOpen,
    sidebarOpen,
    sessions,
    draftPrefill,
    // retrieved sources for latest response
    sources,
    grounded,
    // provider observability
    backendConnected,
    provider,
    providerInitialized,
    providerMock,
    providerModel,
    // getters
    hasMessages,
    documentCount,
    // actions
    setSession,
    setProviderStatus,
    appendUserMessage,
    appendPendingAssistant,
    appendToken,
    finishMessage,
    setGenerating,
    setRetrying,
    setSources,
    clearSources,
    toggleKnowledge,
    toggleContext,
    toggleSidebar,
    resetForNewSession,
    registerSession,
    syncActiveSnapshot,
    snapshotAndSwitch,
    prefill,
    clearPrefill,
    removeMessage,
    setError,
    clearError,
    upsertUploadStatus,
    addDocument,
    removeDocument,
    clearUploadStatus,
  }
})
