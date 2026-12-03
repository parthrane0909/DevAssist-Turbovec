<script setup lang="ts">
import { ref } from 'vue'

import { useDocuments } from '../composables/useDocuments'
import { useChatStore } from '../stores/chatStore'

const MAX_FILE_SIZE = 5 * 1024 * 1024 // 5 MiB — mirrors the backend limit
const ALLOWED_EXTENSIONS = ['.pdf', '.txt', '.md']

const chat = useChatStore()
const { uploadFiles } = useDocuments()
const inputRef = ref<HTMLInputElement | null>(null)
const dragging = ref(false)

function extensionOf(name: string): string {
  const dot = name.lastIndexOf('.')
  return dot === -1 ? '' : name.slice(dot).toLowerCase()
}

function clientSideCheck(file: File): string | null {
  if (!ALLOWED_EXTENSIONS.includes(extensionOf(file.name))) {
    return `Unsupported file type — allowed: ${ALLOWED_EXTENSIONS.join(', ')}`
  }
  if (file.size > MAX_FILE_SIZE) {
    return 'File exceeds the 5 MB limit'
  }
  if (file.size === 0) {
    return 'File is empty'
  }
  return null
}

async function handleFiles(files: FileList | File[] | null): Promise<void> {
  if (!files) return
  const list = Array.from(files)
  for (const file of list) {
    const problem = clientSideCheck(file)
    if (problem) {
      chat.upsertUploadStatus({ filename: file.name, state: 'error', error: problem })
    }
  }
  const acceptable = list.filter((file) => clientSideCheck(file) === null)
  if (acceptable.length > 0) {
    await uploadFiles(acceptable)
  }
}

function onInputChange(event: Event): void {
  const target = event.target as HTMLInputElement
  void handleFiles(target.files)
  target.value = '' // allow re-selecting the same file
}

function onDrop(event: DragEvent): void {
  dragging.value = false
  void handleFiles(event.dataTransfer?.files ?? null)
}
</script>

<template>
  <div
    class="rounded-lg border border-dashed border-[var(--color-border)] bg-[rgba(255,255,255,0.02)] p-4 text-center transition-colors"
    :class="dragging ? 'border-[var(--color-border-strong)] bg-[rgba(255,255,255,0.04)]' : ''"
    @dragover.prevent="dragging = true"
    @dragleave.prevent="dragging = false"
    @drop.prevent="onDrop"
  >
    <p class="text-sm text-[var(--color-secondary)]">
      Drop files here or
      <button
        type="button"
        class="font-medium text-[var(--color-ink)] underline-offset-2 hover:text-[var(--color-ink)] hover:underline"
        @click="inputRef?.click()"
      >
        browse
      </button>
    </p>
    <p class="mt-1 text-xs text-[var(--color-muted)]">
      PDF, TXT, Markdown · max 5 MB each
    </p>

    <input
      ref="inputRef"
      type="file"
      multiple
      class="hidden"
      accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
      data-testid="file-input"
      @change="onInputChange"
    >

    <!-- Upload status -->
    <ul
      v-if="chat.uploadStatuses.length > 0"
      class="mt-3 flex flex-col gap-2 text-left"
    >
      <li
        v-for="status in chat.uploadStatuses"
        :key="status.filename"
        class="rounded-md bg-[rgba(255,255,255,0.03)] px-3 py-2 text-xs"
        :data-testid="`upload-status-${status.filename}`"
      >
        <div class="flex items-center justify-between gap-2">
          <span class="truncate font-medium text-[var(--color-ink)]">{{ status.filename }}</span>
          <span
            v-if="status.state === 'uploading'"
            class="shrink-0 text-[var(--color-muted)]"
            data-testid="upload-state"
          >
            Processing…
          </span>
          <span
            v-else-if="status.state === 'success'"
            class="shrink-0 text-[var(--color-success)]"
            data-testid="upload-state"
          >
            {{ status.chunks }} chunks
          </span>
          <button
            v-else
            type="button"
            class="shrink-0 text-[var(--color-danger)] hover:text-[var(--color-danger)]"
            data-testid="upload-state"
            aria-label="Dismiss upload error"
            @click="chat.clearUploadStatus(status.filename)"
          >
            Failed
          </button>
        </div>
        <p
          v-if="status.state === 'error' && status.error"
          class="mt-1 text-[var(--color-danger)]"
        >
          {{ status.error }}
        </p>
      </li>
    </ul>
  </div>
</template>
