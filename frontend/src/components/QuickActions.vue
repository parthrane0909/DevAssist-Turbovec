<script setup lang="ts">
const emit = defineEmits<{ prefill: [text: string]; focus: [] }>()

/**
 * Programming-only quick actions. Inspired labels adapted to DevAssist's
 * actual purpose. Never bypass the backend programming-only guardrail.
 * `prefill` actions fill the composer; `ask`/focus actions focus it.
 */
interface Action { label: string; kind: 'prefill' | 'focus'; text?: string }

const ACTIONS: Action[] = [
  {
    label: 'Generate Ideas',
    kind: 'prefill',
    text: 'Generate a few programming project or feature ideas for a ',
  },
  {
    label: 'Motion Concept',
    kind: 'prefill',
    text: 'Design a UI motion / software animation concept for ',
  },
  {
    label: 'Market Analysis',
    kind: 'prefill',
    text: 'Compare these technologies/frameworks for my software project: ',
  },
  { label: 'Ask Anything', kind: 'focus' },
]

function run(action: Action): void {
  if (action.kind === 'focus') {
    emit('focus')
    emit('prefill', '') // focus composer; user types a programming question
    return
  }
  // prefill the composer with a meaningful programming prompt
  if (action.text) emit('prefill', action.text)
}

// icons (inline SVG, monochrome)
const ICONS: Record<string, string> = {
  'Generate Ideas': 'M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2z',
  'Motion Concept': 'M4 12h16M12 4v16M7 7l10 10M17 7L7 17',
  'Market Analysis': 'M4 18V9M10 18V5M16 18v-7M22 18H2',
  'Ask Anything': 'M12 17h.01M9.1 9a3 3 0 1 1 5.8 1c0 2-2.9 2-2.9 4M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
}
</script>

<template>
  <div
    class="da-stagger flex flex-wrap items-center justify-center gap-2"
    data-testid="quick-actions"
  >
    <button
      v-for="a in ACTIONS"
      :key="a.label"
      type="button"
      class="da-btn da-btn--ghost glass inline-flex items-center gap-2 px-3.5 py-2 text-[14px] text-[var(--color-secondary)] hover:text-[var(--color-ink)] active:scale-[0.97]"
      :data-testid="`quick-${a.label.toLowerCase().replace(/\s+/g, '-')}`"
      @click="run(a)"
    >
      <svg
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.6"
        aria-hidden="true"
      >
        <path
          :d="ICONS[a.label]"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <span>{{ a.label }}</span>
    </button>
  </div>
</template>
