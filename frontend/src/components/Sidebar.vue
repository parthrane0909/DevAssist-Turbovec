<script setup lang="ts">
import { ref } from 'vue'

import { useChatStore } from '../stores/chatStore'
import { useSession } from '../composables/useSession'
import BrandLogo from './BrandLogo.vue'

const chat = useChatStore()
const { newSession, switchSession } = useSession()
const collapsed = ref(false)
const knowledgeOpen = ref(false)
const historyOpen = ref(true)

const emit = defineEmits<{ 'toggle-library': []; 'toggle-context': [] }>()

function openKnowledge(): void { knowledgeOpen.value = !knowledgeOpen.value; emit('toggle-library') }
function clearHistory(): void { /* clear local snapshots; keep active session */ chat.sessions.splice(0, chat.sessions.length) }
</script>

<template>
  <aside
    class="flex shrink-0 flex-col gap-2 border-r border-[var(--color-border)] bg-[var(--color-app-secondary)] p-3 transition-[width] duration-200"
    :class="collapsed ? 'w-16' : 'w-[248px]'"
    aria-label="Navigation and chat history"
  >
    <!-- Brand + collapse -->
    <header class="flex items-center justify-between gap-2 px-1 py-1">
      <div class="flex min-w-0 items-center gap-2 text-[var(--color-ink)]">
        <BrandLogo :size="24" />
        <span
          v-if="!collapsed"
          class="truncate text-[14px] font-semibold"
        >DevAssist</span>
      </div>
      <button
        type="button"
        class="rounded-md p-1 text-[var(--color-secondary)] transition-smooth hover:bg-[var(--color-surface-hover)] hover:text-white"
        :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
        :title="collapsed ? 'Expand' : 'Collapse'"
        @click="collapsed = !collapsed"
      >
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"
        ><path d="M15 18l-6-6 6-6" /></svg>
      </button>
    </header>

    <!-- New Chat -->
    <button
      type="button"
      class="da-btn transition-smooth flex h-[44px] items-center justify-center gap-2 border-[var(--color-border-strong)] bg-[rgba(255,255,255,0.06)] text-[14px] font-semibold text-[var(--color-ink)]"
      data-testid="nav-new-session"
      aria-label="New chat"
      @click="newSession()"
    >
      <svg
        width="16"
        height="16"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2.5"
        aria-hidden="true"
      ><path d="M12 5v14M5 12h14" /></svg>
      <span v-if="!collapsed">New Chat</span>
    </button>

    <!-- Main navigation -->
    <nav
      class="flex flex-col gap-0.5"
      aria-label="Main"
    >
      <button
        type="button"
        class="transition-smooth flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-[var(--color-secondary)] hover:bg-[var(--color-surface-hover)] hover:text-white"
        aria-label="Chat history"
        :aria-expanded="historyOpen"
        :class="collapsed ? 'justify-center' : ''"
        @click="historyOpen = !historyOpen"
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          aria-hidden="true"
        ><circle
          cx="12"
          cy="12"
          r="9"
        /><path d="M12 7v5l3 2" /></svg><span v-if="!collapsed">Chat History</span>
      </button>
      <button
        type="button"
        class="transition-smooth flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-[var(--color-secondary)] hover:bg-[var(--color-surface-hover)] hover:text-white"
        aria-label="Knowledge"
        :aria-expanded="knowledgeOpen"
        :class="collapsed ? 'justify-center' : ''"
        @click="openKnowledge"
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          aria-hidden="true"
        ><path d="M4 5a2 2 0 0 1 2-2h9l5 5v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z" /><path d="M15 3v5h5" /></svg><span v-if="!collapsed">Knowledge</span>
      </button>
      <button
        type="button"
        class="transition-smooth flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-[var(--color-secondary)] hover:bg-[var(--color-surface-hover)] hover:text-white"
        aria-label="Context"
        :class="collapsed ? 'justify-center' : ''"
        @click="emit('toggle-context')"
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          aria-hidden="true"
        ><circle
          cx="12"
          cy="12"
          r="3"
        /><path d="M12 2v3M12 19v3M2 12h3M19 12h3" /></svg><span v-if="!collapsed">Context</span>
      </button>
    </nav>

    <!-- Chat history (frontend-only; in-memory snapshots; clearable) -->
    <section
      v-if="!collapsed && historyOpen"
      class="mt-2 flex min-h-0 flex-1 flex-col"
      aria-label="Chat history"
    >
      <div class="flex items-center justify-between px-1 pb-1">
        <h2 class="text-[11px] font-semibold uppercase tracking-wider text-[var(--color-muted)]">
          History
        </h2>
        <button
          type="button"
          class="rounded px-1.5 py-0.5 text-[11px] text-[var(--color-muted)] hover:bg-[var(--color-surface-hover)] hover:text-white"
          aria-label="Clear local history"
          @click="clearHistory()"
        >
          Clear
        </button>
      </div>
      <ul class="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto">
        <li
          v-for="s in chat.sessions"
          :key="s.id"
        >
          <button
            type="button"
            class="transition-smooth flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[12.5px] text-[var(--color-secondary)] hover:bg-[var(--color-surface-hover)] hover:text-white"
            :class="s.id === chat.sessionId ? 'bg-[var(--color-surface-hover)] text-[var(--color-ink)]' : ''"
            @click="switchSession(s.id)"
          >
            <span class="truncate">{{ s.title }}</span>
          </button>
        </li>
        <li
          v-if="chat.sessions.length === 0"
          class="px-2.5 py-1.5 text-[11px] text-[var(--color-muted)]"
        >
          No conversations yet.
        </li>
      </ul>
    </section>

    <!-- Footer: provider status (real) -->
    <footer class="mt-auto border-t border-[var(--color-border)] pt-2">
      <div class="flex items-center gap-2 rounded-lg px-2.5 py-2 text-[11px] text-[var(--color-secondary)]">
        <span
          class="h-7 w-7 shrink-0 rounded-full border border-[var(--color-border)] bg-[rgba(255,255,255,0.05)]"
          aria-hidden="true"
        />
        <span
          v-if="!collapsed"
          class="truncate"
        >{{ chat.backendConnected ? (chat.provider === 'groq' ? 'Groq' : chat.provider === 'mock' ? 'Mock' : chat.provider) : 'Backend offline' }}</span>
      </div>
    </footer>
  </aside>
</template>
