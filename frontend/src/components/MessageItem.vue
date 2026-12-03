<script setup lang="ts">
import { ref } from 'vue'

import type { ChatMessage } from '../types'
import MarkdownContent from './MarkdownContent.vue'

defineProps<{ message: ChatMessage; canRetry?: boolean; retrying?: boolean }>()
defineEmits<{ retry: [messageId: string] }>()

const copied = ref(false)
async function copyMessage(content: string): Promise<void> {
  try {
    if (!navigator.clipboard?.writeText) throw new Error('no clipboard')
    await navigator.clipboard.writeText(content)
    copied.value = true
    setTimeout(() => (copied.value = false), 1500)
  } catch { copied.value = false }
}
</script>

<template>
  <!-- User: right-aligned glass bubble -->
  <div
    v-if="message.role === 'user'"
    class="flex w-full justify-end"
    data-testid="message-user"
  >
    <div
      class="user-message-surface max-w-[78%] rounded-[18px] px-5 py-[15px] text-[16px] leading-relaxed text-[var(--color-ink)]"
      data-testid="user-bubble"
    >
      <p class="whitespace-pre-wrap break-words">
        {{ message.content }}
      </p>
    </div>
  </div>

  <!-- Assistant: left, directly on background -->
  <div
    v-else
    class="flex w-full justify-start"
    data-testid="message-assistant"
  >
    <div
      class="assistant-message-surface max-w-[820px] flex-1"
      data-testid="assistant-bubble"
    >
      <div class="mb-1.5 flex items-center gap-2 text-[11px] font-medium text-[var(--color-muted)]">
        <span class="inline-flex h-4 w-4 items-center justify-center rounded-full border border-[var(--color-border)] text-[9px]">D</span>
        DevAssist
      </div>
      <MarkdownContent :content="message.content" />
      <span
        v-if="message.status === 'streaming'"
        class="streaming-cursor"
        aria-label="Generating"
        data-testid="streaming-cursor"
      />

      <div
        v-if="message.status !== 'streaming'"
        class="mt-1.5 flex items-center gap-3"
      >
        <button
          type="button"
          class="rounded-md px-1.5 py-0.5 text-[11px] text-[var(--color-muted)] transition-smooth hover:bg-[var(--color-surface-hover)] hover:text-white"
          data-testid="copy-message"
          @click="copyMessage(message.content)"
        >
          {{ copied ? 'Copied' : 'Copy' }}
        </button>
        <template v-if="message.status === 'error'">
          <button
            type="button"
            class="rounded-md border border-[var(--color-border)] px-2 py-0.5 text-[11px] text-[var(--color-secondary)] transition-smooth hover:bg-[var(--color-surface-hover)] hover:text-white disabled:opacity-50"
            data-testid="retry-button"
            :disabled="!canRetry || retrying"
            @click="$emit('retry', message.id)"
          >
            {{ retrying ? 'Retrying…' : 'Try again' }}
          </button>
          <span
            v-if="message.content === ''"
            class="text-[12px] text-[var(--color-danger)]"
            data-testid="message-error"
          >The response could not be generated.</span>
        </template>
      </div>
      <span
        v-if="retrying"
        class="mt-1 inline-block text-[11px] text-[var(--color-secondary)]"
        data-testid="retry-progress"
        aria-live="polite"
      >Retrying…</span>
    </div>
  </div>
</template>
