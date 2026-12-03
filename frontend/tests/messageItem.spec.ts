/** Unit tests: message rendering (user/assistant, streaming, errors). */

import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import MessageItem from '../src/components/MessageItem.vue'
import type { ChatMessage } from '../src/types'

function makeMessage(overrides: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id: 'msg-1',
    role: 'assistant',
    content: '',
    status: 'complete',
    createdAt: Date.now(),
    ...overrides,
  }
}

function mountMessage(message: ChatMessage) {
  return mount(MessageItem, { props: { message }, attachTo: document.body })
}

describe('MessageItem', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders user messages as plain text', () => {
    const wrapper = mountMessage(
      makeMessage({ role: 'user', content: 'How do I fix a segfault?' }),
    )
    expect(wrapper.get('[data-testid="user-bubble"]').text()).toContain('How do I fix a segfault?')
    wrapper.unmount()
  })

  it('preserves multiline user content', () => {
    const wrapper = mountMessage(makeMessage({ role: 'user', content: 'line one\nline two' }))
    const bubble = wrapper.get('[data-testid="user-bubble"] p')
    expect(bubble.classes()).toContain('whitespace-pre-wrap')
    expect(bubble.text()).toContain('line one')
    wrapper.unmount()
  })

  it('renders assistant messages as markdown', () => {
    const wrapper = mountMessage(
      makeMessage({ role: 'assistant', content: '## Steps\n\nUse `map()`.' }),
    )
    const bubble = wrapper.get('[data-testid="assistant-bubble"]')
    expect(bubble.find('h2').exists()).toBe(true)
    expect(bubble.find('code').exists()).toBe(true)
    wrapper.unmount()
  })

  it('sanitizes dangerous assistant content', () => {
    const wrapper = mountMessage(
      makeMessage({
        role: 'assistant',
        content: 'hello <script>alert("boom")</script> <img src=x onerror="alert(1)">',
      }),
    )
    const html = wrapper.get('[data-testid="assistant-bubble"]').html()
    expect(html).not.toContain('<script>') // no executable elements
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img') // dangerous markup reduced to inert text
    wrapper.unmount()
  })

  it('shows the streaming cursor while generating', () => {
    const wrapper = mountMessage(
      makeMessage({ role: 'assistant', content: 'Partial answer', status: 'streaming' }),
    )
    expect(wrapper.find('[data-testid="streaming-cursor"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('hides the cursor once complete', () => {
    const wrapper = mountMessage(
      makeMessage({ role: 'assistant', content: 'Done.', status: 'complete' }),
    )
    expect(wrapper.find('[data-testid="streaming-cursor"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('renders an error notice when no content was produced', () => {
    const wrapper = mountMessage(makeMessage({ status: 'error', content: '' }))
    expect(wrapper.get('[data-testid="message-error"]').text()).toContain(
      'could not be generated',
    )
    wrapper.unmount()
  })

  it('keeps partial content when a stream fails midway', () => {
    const wrapper = mountMessage(
      makeMessage({ status: 'error', content: 'partial answer' }),
    )
    expect(wrapper.find('[data-testid="message-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="assistant-bubble"]').text()).toContain('partial answer')
    wrapper.unmount()
  })

  it('shows a retry button on a failed assistant message and emits retry', async () => {
    const wrapper = mount(MessageItem, {
      props: { message: { id: 'a1', role: 'assistant', content: '', status: 'error', createdAt: 0 }, canRetry: true },
    })
    const btn = wrapper.get('[data-testid="retry-button"]')
    expect(btn.attributes('disabled')).toBeUndefined()
    await btn.trigger('click')
    expect(wrapper.emitted('retry')?.[0]).toEqual(['a1'])
  })

  it('disables retry while another generation is active', () => {
    const wrapper = mount(MessageItem, {
      props: { message: { id: 'a1', role: 'assistant', content: '', status: 'error', createdAt: 0 }, canRetry: false },
    })
    expect(wrapper.get('[data-testid="retry-button"]').attributes('disabled')).toBeDefined()
  })

  it('indicates retry progress', () => {
    const wrapper = mount(MessageItem, {
      props: { message: { id: 'a1', role: 'assistant', content: '', status: 'streaming', createdAt: 0 }, retrying: true },
    })
    expect(wrapper.find('[data-testid="retry-progress"]').exists()).toBe(true)
  })
})
