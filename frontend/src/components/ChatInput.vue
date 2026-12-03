<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'

import { useDocuments } from '../composables/useDocuments'
import { sendChatMessage } from '../services/chatSocket'
import { useChatStore } from '../stores/chatStore'

const chat = useChatStore()
const { uploadFiles } = useDocuments()
const draft = ref('')
const textareaRef = ref<HTMLTextAreaElement | null>(null)
const fileRef = ref<HTMLInputElement | null>(null)

function submit(): void {
  const text = draft.value.trim()
  if (!text || chat.generating) return
  if (sendChatMessage(text)) {
    draft.value = ''
    void nextTick(() => textareaRef.value?.focus())
  }
}

function onKeydown(event: KeyboardEvent): void {
  // Enter submits; Shift+Enter inserts a newline.
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}

// Auto-grow textarea
function autoGrow(): void {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 200)}px`
}

// Receive prefill from quick actions / sidebar / empty-state.
watch(
  () => chat.draftPrefill,
  (value) => {
    if (value === null) return
    if (value === '') { textareaRef.value?.focus(); chat.clearPrefill(); return }
    draft.value = value
    chat.clearPrefill()
    void nextTick(() => { autoGrow(); textareaRef.value?.focus() })
  },
)

function onPickFiles(event: Event): void {
  const input = event.target as HTMLInputElement
  if (input.files) void uploadFiles(input.files)
  input.value = ''
}

watch(() => chat.messages.length, () => void nextTick(() => textareaRef.value?.focus()))
</script>

<template>
  <div class="glass-strong da-press transition-smooth w-full min-h-[165px] rounded-2xl p-5">
    <textarea
      ref="textareaRef"
      v-model="draft"
      rows="1"
      data-testid="chat-input"
      placeholder="What do you want to know?"
      aria-label="Message"
      class="composer-input max-h-[240px] min-h-[44px] w-full resize-none bg-transparent px-1.5 py-1.5 text-[18px] leading-relaxed text-[var(--color-ink)] placeholder-[var(--color-muted)] focus:outline-none focus-visible:outline-none"
      :disabled="chat.generating"
      @keydown="onKeydown"
      @input="autoGrow"
    />

    <div class="mt-2 flex items-center justify-between gap-2">
      <!-- LEFT: clearly-documented non-interactive mode display.
           No alternate modes exist, so no fake model selector (spec). -->
      <span
        class="inline-flex select-none items-center gap-1.5 rounded-full border border-[var(--color-border)] px-2.5 py-1 text-[11px] text-[var(--color-muted)]"
        title="Mode: Auto — no alternate modes in this build"
        aria-label="Mode Auto"
      >
        <svg
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          aria-hidden="true"
        ><path
          d="M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"
          stroke-linejoin="round"
        /></svg>
        Auto
      </span>

      <div class="flex items-center gap-1.5">
        <!-- Attachment: invokes the real upload flow (PDF/TXT/MD, 5 MB) -->
        <button
          type="button"
          class="transition-smooth inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--color-border)] text-[var(--color-secondary)] hover:bg-[var(--color-surface-hover)] hover:text-[var(--color-ink)]"
          aria-label="Attach file"
          title="Attach file (PDF, TXT, Markdown · 5 MB)"
          @click="fileRef?.click()"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            aria-hidden="true"
          ><path d="M21.4 11.05 12.25 20.2a5 5 0 0 1-7.07-7.07l9.2-9.19a3 3 0 0 1 4.24 4.24l-9.2 9.19a1 1 0 0 1-1.41-1.41l8.49-8.49" /></svg>
        </button>
        <input
          ref="fileRef"
          type="file"
          class="hidden"
          accept=".pdf,.txt,.md"
          multiple
          data-testid="composer-file-input"
          @change="onPickFiles"
        >

        <!-- Send -->
        <button
          type="button"
          data-testid="send-button"
          class="da-btn da-btn--primary min-h-9 transition-smooth inline-flex items-center justify-center gap-1.5 bg-[var(--color-accent)] px-3.5 text-[14px] font-semibold text-[#050505]"
          :disabled="chat.generating || draft.trim().length === 0"
          aria-label="Send"
          @click="submit"
        >
          <span v-if="chat.generating">Generating…</span>
          <template v-else>
            <svg
              class="da-icon da-icon--send"
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              aria-hidden="true"
            ><path d="m22 2-7 20-4-9-9-4z" /><path d="M22 2 11 13" /></svg>
            <span class="hidden sm:inline">Send</span>
          </template>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* seamless glass container: no bright border/ring/glow on focus-within */
/* subtle accessible indicator on the actual textarea only (not whole box) */
.composer-input:focus-visible {
  outline: none;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.18);
  border-radius: 8px;
}
</style>
