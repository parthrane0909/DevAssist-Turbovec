/** Unit tests: chat store state transitions. */

import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { useChatStore } from '../src/stores/chatStore'

describe('chatStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('starts with no session, messages or documents', () => {
    const chat = useChatStore()
    expect(chat.sessionId).toBeNull()
    expect(chat.messages).toEqual([])
    expect(chat.generating).toBe(false)
    expect(chat.connection).toBe('idle')
    expect(chat.lastError).toBeNull()
    expect(chat.hasMessages).toBe(false)
  })

  it('stores the session id', () => {
    const chat = useChatStore()
    chat.setSession('abc-123')
    expect(chat.sessionId).toBe('abc-123')
  })

  it('appends user and pending assistant messages', () => {
    const chat = useChatStore()
    chat.appendUserMessage('How do I debounce?')
    const pending = chat.appendPendingAssistant()
    expect(chat.messages).toHaveLength(2)
    expect(chat.messages[0]).toMatchObject({ role: 'user', content: 'How do I debounce?' })
    expect(pending.status).toBe('streaming')
    expect(chat.hasMessages).toBe(true)
  })

  it('streams tokens into the pending message only', () => {
    const chat = useChatStore()
    const pending = chat.appendPendingAssistant()
    chat.appendToken(pending.id, 'Use ')
    chat.appendToken(pending.id, 'lodash.')
    expect(chat.messages[0].content).toBe('Use lodash.')
  })

  it('ignores tokens that arrive after completion', () => {
    const chat = useChatStore()
    const pending = chat.appendPendingAssistant()
    chat.appendToken(pending.id, 'Hello')
    chat.finishMessage(pending.id, 'complete')
    chat.appendToken(pending.id, 'late token')
    expect(chat.messages[0].content).toBe('Hello')
  })

  it('marks messages complete or failed', () => {
    const chat = useChatStore()
    const pending = chat.appendPendingAssistant()
    chat.finishMessage(pending.id, 'error')
    expect(chat.messages[0].status).toBe('error')
  })

  it('tracks and clears errors', () => {
    const chat = useChatStore()
    chat.setError('Traffic is high. Please wait 10 seconds before asking again.')
    expect(chat.lastError).toContain('Traffic is high')
    chat.clearError()
    expect(chat.lastError).toBeNull()
  })

  it('upserts upload status per filename', () => {
    const chat = useChatStore()
    chat.upsertUploadStatus({ filename: 'a.txt', state: 'uploading' })
    chat.upsertUploadStatus({ filename: 'a.txt', state: 'success', chunks: 4 })
    expect(chat.uploadStatuses).toHaveLength(1)
    expect(chat.uploadStatuses[0]).toEqual({ filename: 'a.txt', state: 'success', chunks: 4 })
  })

  it('adds and removes documents', () => {
    const chat = useChatStore()
    chat.addDocument({
      documentId: 'doc-1',
      filename: 'spec.pdf',
      chunksProcessed: 12,
      uploadedAt: Date.now(),
    })
    expect(chat.documentCount).toBe(1)
    chat.removeDocument('doc-1')
    expect(chat.documentCount).toBe(0)
  })
})
