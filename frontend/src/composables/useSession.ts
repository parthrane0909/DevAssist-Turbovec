/** Session bootstrap: create a backend session and open the chat socket. */

import { ref } from 'vue'

import { connect, disconnect } from '../services/chatSocket'
import { ApiError, createSession, deleteSession, getProviderStatus } from '../services/api'
import { useChatStore } from '../stores/chatStore'

export function useSession() {
  const chat = useChatStore()
  const initializing = ref(false)
  const initError = ref<string | null>(null)

  async function initialize(): Promise<void> {
    if (chat.sessionId || initializing.value) return
    initializing.value = true
    initError.value = null
    try {
      // Safe provider status first — also proves backend reachability.
      // Secrets are never returned; absence never implies Groq is working.
      try {
        const status = await getProviderStatus()
        chat.setProviderStatus({
          backendConnected: true,
          provider: status.provider,
          providerInitialized: status.provider_initialized,
          mock: status.mock,
          model: status.model ?? null,
        })
      } catch {
        chat.setProviderStatus({
          backendConnected: false,
          provider: 'unknown',
          providerInitialized: false,
          mock: false,
          model: null,
        })
      }

      const { session_id } = await createSession()
      chat.setSession(session_id)
      chat.registerSession(session_id)
      connect(session_id)
    } catch (error) {
      initError.value =
        error instanceof ApiError ? error.message : 'Could not start a session.'
      chat.setError(initError.value)
    } finally {
      initializing.value = false
    }
  }

  async function newSession(): Promise<void> {
    disconnect()
    try {
      const { session_id } = await createSession()
      chat.resetForNewSession(session_id)
      chat.registerSession(session_id)
      connect(session_id)
    } catch (error) {
      chat.setError(error instanceof ApiError ? error.message : 'Could not start a new session.')
    }
  }

  async function deleteCurrentSession(): Promise<void> {
    const id = chat.sessionId
    if (!id) return
    disconnect()
    try {
      await deleteSession(id)
    } catch {
      // session already gone / unreachable; still reset locally
    }
    await newSession()
  }

  async function switchSession(id: string): Promise<void> {
    if (!id || id === chat.sessionId) return
    disconnect()
    chat.snapshotAndSwitch(id)
    connect(id)
  }

  return { initializing, initError, initialize, newSession, deleteCurrentSession, switchSession }
}
