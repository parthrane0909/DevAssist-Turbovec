<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'

import { renderMarkdown } from '../services/markdown'

const props = defineProps<{ content: string }>()

const html = computed(() => renderMarkdown(props.content))
const root = ref<HTMLElement | null>(null)

async function copyText(text: string, button: HTMLButtonElement): Promise<void> {
  const original = button.textContent ?? 'Copy'
  try {
    if (!navigator.clipboard?.writeText) throw new Error('clipboard unavailable')
    await navigator.clipboard.writeText(text) // exact code, no labels/line numbers
    button.textContent = 'Copied!'
    button.classList.add('copy-ok')
    button.classList.remove('copy-fail')
  } catch {
    button.textContent = 'Copy failed'
    button.classList.add('copy-fail')
    button.classList.remove('copy-ok')
  } finally {
    setTimeout(() => {
      button.textContent = original
      button.classList.remove('copy-ok', 'copy-fail')
    }, 1500)
  }
}

// Wrap each sanitized code block with a language label + a real copy button.
// The button is injected into the DOM AFTER DOMPurify sanitization; it copies
// only `code.textContent`, never the label, never unsanitized content.
function processCodeBlocks(): void {
  const el = root.value
  if (!el) return
  el.querySelectorAll('pre').forEach((pre) => {
    if (pre.parentElement?.classList.contains('code-block')) return
    const code = pre.querySelector('code')
    if (!code) return

    const wrapper = document.createElement('div')
    wrapper.className = 'code-block'
    pre.parentNode?.insertBefore(wrapper, pre)
    wrapper.appendChild(pre)

    const langClass = Array.from(code.classList).find((c) => c.startsWith('language-'))
    const lang = langClass ? langClass.slice('language-'.length) : ''
    if (lang) {
      const label = document.createElement('span')
      label.className = 'code-lang'
      label.textContent = lang
      wrapper.appendChild(label)
    }

    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'copy-btn'
    button.textContent = 'Copy'
    button.setAttribute('aria-label', 'Copy code')
    button.addEventListener('click', () => void copyText(code.textContent ?? '', button))
    wrapper.appendChild(button)
  })
}

onMounted(() => void nextTick(processCodeBlocks))
watch(html, () => void nextTick(processCodeBlocks))
</script>

<template>
  <!-- Sanitized by DOMPurify inside renderMarkdown before reaching v-html. -->
  <div
    ref="root"
    class="md-content"
    v-html="html"
  />
</template>
