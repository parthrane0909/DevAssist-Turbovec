/** Phase 4/5: context panel + nav rail show only real state. */
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import ContextPanel from '../src/components/ContextPanel.vue'
import { useChatStore } from '../src/stores/chatStore'

describe('ContextPanel', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('shows sources only when really retrieved (not grounded otherwise)', () => {
    const chat = useChatStore()
    const wrapper = mount(ContextPanel)
    expect(wrapper.text()).toContain('Not document-grounded')
    expect(wrapper.text()).toContain('No sources retrieved')

    chat.setSources([{ filename: 'a.md', chunk_index: 0, excerpt: 'real excerpt', score: 0.5 }], true)
    return wrapper.vm.$nextTick().then(() => {
      expect(wrapper.text()).toContain('Answer grounded in uploaded documents')
      expect(wrapper.text()).toContain('a.md')
      expect(wrapper.text()).toContain('real excerpt')
      expect(wrapper.text()).toContain('0.500')
    })
  })

  it('shows provider + safe model, never secrets', () => {
    const chat = useChatStore()
    chat.setProviderStatus({ backendConnected: true, provider: 'groq', providerInitialized: true, mock: false, model: 'openai/gpt-oss-120b' })
    const wrapper = mount(ContextPanel)
    expect(wrapper.text()).toContain('Groq')
    expect(wrapper.text()).toContain('openai/gpt-oss-120b')
    expect(wrapper.text()).not.toContain('gsk_')
  })
})
