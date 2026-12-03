<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { useSession } from '../composables/useSession'
import { useChatStore } from '../stores/chatStore'
import { retryMessage } from '../services/chatSocket'
import BrandLogo from './BrandLogo.vue'
import ChatInput from './ChatInput.vue'
import MessageItem from './MessageItem.vue'
import QuickActions from './QuickActions.vue'

const chat = useChatStore()
const { initialize, initializing, initError } = useSession()
const scroller = ref<HTMLElement | null>(null)

const conversationTitle = computed(() => {
  const active = chat.sessions.find((x) => x.id === chat.sessionId)
  return active?.title && active.title !== 'New conversation' ? active.title : 'New conversation'
})

const connectionLabel = computed(() => {
  switch (chat.connection) {
    case 'open': return 'WS connected'
    case 'connecting': return 'WS connecting…'
    case 'error': return 'WS error'
    case 'closed': return 'WS disconnected'
    default: return 'WS offline'
  }
})

const providerLabel = computed(() => {
  if (!chat.backendConnected) return 'Backend offline'
  const name = chat.provider === 'groq' ? 'Groq' : chat.provider === 'mock' ? 'Mock' : chat.provider
  return `${name} provider · ${chat.providerInitialized ? 'initialized' : 'not initialized'}`
})

const connectionTone = computed(() => {
  switch (chat.connection) {
    case 'open': return 'text-[var(--color-success)]'
    case 'connecting': return 'text-[var(--color-warning)]'
    case 'error': return 'text-[var(--color-danger)]'
    default: return 'text-[var(--color-muted)]'
  }
})

function onQuickPrefill(text: string): void { chat.prefill(text) }

watch(
  () => chat.messages.map((m) => m.content.length).join('|'),
  () => void nextTick(() => scroller.value?.scrollTo({ top: scroller.value.scrollHeight })),
)
</script>

<template>
  <main class="relative flex min-h-0 min-w-0 flex-1 flex-col">
    <!-- Header -->
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--color-border)] px-5 py-3.5 backdrop-blur-md sm:px-7">
      <div class="flex min-w-0 items-center gap-2">
        <button
          type="button"
          class="rounded-md p-1 text-[var(--color-secondary)] transition-smooth hover:bg-[var(--color-surface-hover)] hover:text-white md:hidden"
          aria-label="Open menu"
          data-testid="mobile-menu"
          @click="chat.toggleSidebar()"
        >
          <svg
            width="17"
            height="17"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            aria-hidden="true"
          ><path d="M3 6h18M3 12h18M3 18h18" /></svg>
        </button>
        <h2 class="truncate text-[13px] font-semibold text-[var(--color-ink)]">
          {{ conversationTitle }}
        </h2>
        <p class="hidden text-[11px] text-[var(--color-muted)] sm:block">
          Programming-only assistant with document RAG
        </p>
      </div>
      <div class="flex items-center gap-2">
        <span
          class="flex items-center gap-2 rounded-full border border-[var(--color-border)] px-3 py-1 text-xs font-medium"
          :class="connectionTone"
          data-testid="connection-status"
        >
          <span
            class="h-1.5 w-1.5 rounded-full bg-current"
            aria-hidden="true"
          />{{ connectionLabel }}
        </span>
        <span
          class="hidden items-center gap-2 rounded-full border border-[var(--color-border)] px-3 py-1 text-xs font-medium text-[var(--color-secondary)] md:flex"
          data-testid="provider-status"
        >{{ providerLabel }}</span>
        <span
          v-if="chat.providerMock"
          class="rounded-full border border-[var(--color-warning)] px-3 py-1 text-xs font-medium text-[var(--color-warning)]"
          data-testid="mock-indicator"
        >Mock mode</span>
      </div>
    </header>

    <!-- Error banner -->
    <div
      v-if="chat.lastError"
      class="flex items-center justify-between gap-4 border-b border-[var(--color-danger)] bg-[rgba(228,123,123,0.08)] px-5 py-2.5 text-sm text-[var(--color-danger)] sm:px-7"
      role="alert"
      data-testid="error-banner"
    >
      <span>{{ chat.lastError }}</span>
      <button
        type="button"
        class="shrink-0 rounded px-2 py-0.5 hover:bg-[rgba(228,123,123,0.12)]"
        @click="chat.clearError()"
      >
        Dismiss
      </button>
    </div>

    <!-- ===================== WELCOME / EMPTY CHAT ===================== -->
    <div
      v-if="!chat.hasMessages"
      class="relative flex min-h-0 flex-1 flex-col items-center justify-center px-5"
      data-testid="welcome-screen"
    >
      <div
        class="vertical-beam"
        aria-hidden="true"
      />
      <div class="relative z-[1] flex w-full max-w-[1000px] flex-col items-center gap-7">
        <BrandLogo :size="44" />
        <h1 class="da-enter text-center text-[36px] font-semibold tracking-tight text-[var(--color-ink)] sm:text-[42px]">
          How can I help you today?
        </h1>
        <p class="-mt-3 max-w-[640px] text-center text-[17px] leading-relaxed text-[var(--color-secondary)]">
          Your intelligent companion for programming, problem-solving and building better software.
        </p>
        <div class="w-full">
          <ChatInput />
        </div>
        <QuickActions @prefill="onQuickPrefill" />
        <button
          v-if="!chat.sessionId && initError"
          type="button"
          class="rounded-lg border border-[var(--color-border)] px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-hover)] disabled:opacity-60"
          :disabled="initializing"
          @click="initialize()"
        >
          {{ initializing ? 'Connecting…' : 'Retry connection' }}
        </button>
      </div>
    </div>

    <!-- ===================== CHAT RESPONSE SCREEN ===================== -->
    <template v-else>
      <div
        ref="scroller"
        class="min-h-0 flex-1 overflow-y-auto px-5 py-6 sm:px-7"
        data-testid="message-list"
      >
        <div class="mx-auto flex max-w-[820px] flex-col gap-5">
          <MessageItem
            v-for="message in chat.messages"
            :key="message.id"
            :message="message"
            :can-retry="!chat.generating"
            :retrying="chat.retryingId === message.id"
            @retry="retryMessage"
          />
          <!-- Sources: actual retrieved backend data only -->
          <div
            v-if="chat.grounded && chat.sources.length"
            class="glass rounded-xl p-3"
            data-testid="sources-panel"
          >
            <p class="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[var(--color-muted)]">
              Sources
            </p>
            <ul class="space-y-1.5">
              <li
                v-for="(src, i) in chat.sources"
                :key="i"
                class="rounded-lg border border-[var(--color-border)] bg-[rgba(255,255,255,0.03)] p-2"
              >
                <span class="truncate font-mono text-[11px] text-[var(--color-ink)]">{{ src.filename }}</span>
                <span class="ml-1 text-[10px] text-[var(--color-muted)]">#{{ src.chunk_index }}</span>
                <p class="mt-1 line-clamp-2 text-[11px] leading-snug text-[var(--color-secondary)]">
                  {{ src.excerpt }}
                </p>
              </li>
            </ul>
          </div>
        </div>
      </div>
      <!-- Composer -->
      <div class="border-t border-[var(--color-border)] px-5 py-4 sm:px-7">
        <div class="mx-auto max-w-[820px]">
          <ChatInput />
        </div>
      </div>
    </template>
  </main>
</template>
