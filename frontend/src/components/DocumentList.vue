<script setup lang="ts">
import { useDocuments } from '../composables/useDocuments'
import { useChatStore } from '../stores/chatStore'

const chat = useChatStore()
const { removeDocument } = useDocuments()

function formatSize(chunks: number): string {
  return `${chunks} chunk${chunks === 1 ? '' : 's'}`
}
</script>

<template>
  <p
    v-if="chat.documents.length === 0"
    class="text-xs text-[var(--color-muted)]"
  >
    No documents yet. Upload notes or specs to ground answers in your own material.
  </p>

  <ul
    v-else
    class="flex flex-col gap-2"
  >
    <li
      v-for="document in chat.documents"
      :key="document.documentId"
      class="group flex items-start gap-2 rounded-md border border-[var(--color-border)] bg-[rgba(255,255,255,0.04)] px-3 py-2"
      :data-testid="`document-${document.filename}`"
    >
      <span
        class="mt-0.5 shrink-0 rounded bg-[rgba(255,255,255,0.10)] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[var(--color-secondary)]"
      >
        {{ document.filename.split('.').pop() }}
      </span>
      <div class="min-w-0 flex-1">
        <p
          class="truncate text-sm text-[var(--color-ink)]"
          :title="document.filename"
        >
          {{ document.filename }}
        </p>
        <p class="text-[11px] text-[var(--color-muted)]">
          {{ formatSize(document.chunksProcessed) }}
        </p>
      </div>
      <button
        type="button"
        class="shrink-0 rounded p-1 text-[var(--color-muted)] opacity-0 transition-opacity group-hover:opacity-100 hover:bg-[rgba(255,255,255,0.10)] hover:text-[var(--color-danger)] focus:opacity-100"
        :aria-label="`Remove ${document.filename}`"
        :data-testid="`remove-${document.filename}`"
        @click="removeDocument(document.documentId)"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-4 w-4"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"
        >
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            d="M6 18L18 6M6 6l12 12"
          />
        </svg>
      </button>
    </li>
  </ul>
</template>
