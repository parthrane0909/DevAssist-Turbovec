<script setup lang="ts">
/**
 * Original DevAssist geometric AI brand mark. Monochrome white/silver, clean
 * minimal strokes, connected angular language; no third-party trademark.
 * Recognizable at 24px. Icon-only or horizontal wordmark; subtle glow.
 */
withDefaults(
  defineProps<{ size?: number; glow?: boolean; variant?: 'icon' | 'horizontal'; label?: string }>(),
  { size: 28, glow: true, variant: 'icon', label: 'DevAssist' },
)
</script>

<template>
  <span class="inline-flex items-center gap-2 text-[var(--color-ink)]">
    <svg
      :width="size"
      :height="size"
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      :class="['shrink-0', glow ? 'da-logo-glow' : '']"
      role="img"
      :aria-label="label"
    >
      <!-- connected angular / folded geometric form -->
      <path
        d="M16 3 L27 9.5 L27 22.5 L16 29 L5 22.5 L5 9.5 Z"
        stroke="currentColor"
        stroke-width="1.4"
        stroke-linejoin="round"
        fill="none"
      />
      <path
        d="M11 11 L16 14 L21 11 M16 14 L16 22 M11 19 L16 22 L21 19"
        stroke="currentColor"
        stroke-width="1.4"
        stroke-linecap="round"
        stroke-linejoin="round"
        fill="none"
      />
      <circle
        cx="16"
        cy="14"
        r="1.5"
        fill="currentColor"
      />
      <!-- soft silver sweep -->
      <path
        d="M8 9.5 L16 5 L24 9.5"
        stroke="currentColor"
        stroke-width="0.7"
        opacity="0.5"
        stroke-linecap="round"
      />
    </svg>
    <span
      v-if="variant === 'horizontal'"
      class="font-semibold tracking-tight text-[var(--color-ink)]"
      :style="{ fontSize: `${Math.round(size * 0.62)}px` }"
    >DevAssist</span>
  </span>
</template>
