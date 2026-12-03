<script setup lang="ts">
import { computed } from 'vue'

import { useChatStore } from '../stores/chatStore'

const chat = useChatStore()

const providerLabel = computed(() => {
  if (!chat.backendConnected) return 'Backend offline'
  return chat.provider === 'groq' ? 'Groq' : chat.provider === 'mock' ? 'Mock' : chat.provider
})

const recent = computed(() => chat.messages.slice(-6))
</script>

<template>
  <aside
    class="flex w-72 shrink-0 flex-col gap-4 overflow-y-auto border-l border-[var(--color-border)] bg-[var(--color-app-secondary)] p-4"
    aria-label="Context panel"
  >
    <header class="flex items-center justify-between">
      <h2 class="text-xs font-semibold uppercase tracking-wider text-[var(--color-secondary)]">
        Context
      </h2>
      <button
        type="button"
        class="rounded p-1 text-[var(--color-secondary)] hover:bg-[var(--color-surface-hover)] hover:text-[var(--color-ink)]"
        aria-label="Collapse context panel"
        title="Collapse"
        @click="chat.toggleContext()"
      >
        <svg
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"
        ><path d="M9 18l6-6-6-6" /></svg>
      </button>
    </header>

    <!-- Current conversation -->
    <section>
      <h3 class="mb-1.5 text-xs font-medium text-[var(--color-ink)]">
        Current conversation
      </h3>
      <ul class="space-y-1 text-[11px] text-[var(--color-secondary)]">
        <li>Session: <span class="font-mono text-[var(--color-ink)]">{{ chat.sessionId ? chat.sessionId.slice(0, 8) + '…' : '—' }}</span></li>
        <li>Messages: {{ chat.messages.length }}</li>
        <li>Generation: <span :class="chat.generating ? 'text-[var(--color-warning)]' : 'text-[var(--color-ink)]'">{{ chat.generating ? 'active' : 'idle' }}</span></li>
      </ul>
      <p
        v-if="recent.length === 0"
        class="mt-2 text-[11px] text-[var(--color-muted)]"
      >
        No messages yet.
      </p>
    </section>

    <!-- Knowledge context -->
    <section>
      <h3 class="mb-1.5 text-xs font-medium text-[var(--color-ink)]">
        Knowledge context
      </h3>
      <p class="mb-1.5 text-[11px] text-[var(--color-muted)]">
        {{ chat.documentCount }} document(s) indexed
      </p>
      <ul class="space-y-1 text-[11px] text-[var(--color-secondary)]">
        <li
          v-for="doc in chat.documents"
          :key="doc.documentId"
          class="truncate"
        >
          {{ doc.filename }} · {{ doc.chunksProcessed }} chunks
        </li>
      </ul>
      <p
        v-if="chat.documentCount === 0"
        class="text-[11px] text-[var(--color-muted)]"
      >
        No documents uploaded.
      </p>
    </section>

    <!-- Retrieved sources for the latest response (real backend data only) -->
    <section data-testid="sources-panel">
      <h3 class="mb-1.5 text-xs font-medium text-[var(--color-ink)]">
        Retrieved sources
      </h3>
      <p
        class="mb-1.5 text-[11px]"
        :class="chat.grounded ? 'text-[var(--color-ink)]' : 'text-[var(--color-muted)]'"
      >
        {{ chat.grounded ? 'Answer grounded in uploaded documents' : 'Not document-grounded' }}
      </p>
      <ol class="space-y-2">
        <li
          v-for="(src, i) in chat.sources"
          :key="i"
          class="rounded-lg border border-[var(--color-border)] bg-[rgba(255,255,255,0.04)] p-2"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="truncate font-mono text-[11px] text-[var(--color-ink)]">{{ src.filename }}</span>
            <span class="shrink-0 text-[10px] text-[var(--color-muted)]">#{{ src.chunk_index }}</span>
          </div>
          <p class="mt-1 line-clamp-3 text-[11px] leading-snug text-[var(--color-secondary)]">
            {{ src.excerpt }}
          </p>
          <p class="mt-1 text-[10px] text-[var(--color-muted)]">
            score {{ src.score.toFixed(3) }}
          </p>
        </li>
      </ol>
      <p
        v-if="chat.sources.length === 0"
        class="text-[11px] text-[var(--color-muted)]"
      >
        No sources retrieved for the latest response.
      </p>
    </section>

    <!-- AI configuration (safe; no secrets) -->
    <section>
      <h3 class="mb-1.5 text-xs font-medium text-[var(--color-ink)]">
        AI configuration
      </h3>
      <ul class="space-y-1 text-[11px] text-[var(--color-secondary)]">
        <li>Provider: <span class="text-[var(--color-ink)]">{{ providerLabel }}</span></li>
        <li>Initialized: {{ chat.providerInitialized ? 'yes' : 'no' }}</li>
        <li v-if="chat.providerModel">
          Model: <span class="text-[var(--color-ink)]">{{ chat.providerModel }}</span>
        </li>
        <li
          v-if="chat.providerMock"
          class="text-[var(--color-warning)]"
        >
          Mock mode (not real inference)
        </li>
      </ul>
    </section>
  </aside>
</template>
