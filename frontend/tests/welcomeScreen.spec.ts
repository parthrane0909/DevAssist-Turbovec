/** Welcome screen + quick actions + dark design structure. */
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../src/services/chatSocket', () => ({
  sendChatMessage: vi.fn(() => true),
  connect: vi.fn(),
  disconnect: vi.fn(),
  retryMessage: vi.fn(() => true),
  resetSocketForTests: vi.fn(),
}))

import ChatWindow from '../src/components/ChatWindow.vue'
import QuickActions from '../src/components/QuickActions.vue'
import { useChatStore } from '../src/stores/chatStore'

beforeEach(() => setActivePinia(createPinia()))

describe('Welcome screen', () => {
  it('renders heading, composer, logo, quick actions when no messages', () => {
    const wrapper = mount(ChatWindow)
    expect(wrapper.find('[data-testid="welcome-screen"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('How can I help you today?')
    expect(wrapper.find('[data-testid="chat-input"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="quick-actions"]').exists()).toBe(true)
    expect(wrapper.find('svg').exists()).toBe(true) // brand logo
    wrapper.unmount()
  })

  it('placeholder is "What do you want to know?"', () => {
    const wrapper = mount(ChatWindow)
    expect(wrapper.get('[data-testid="chat-input"]').attributes('placeholder')).toBe('What do you want to know?')
    wrapper.unmount()
  })

  it('has no fake controls (mode is a documented static display)', () => {
    const wrapper = mount(ChatWindow)
    // "Auto" is not a button
    expect(wrapper.find('button[aria-label="Mode Auto"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Auto')
    wrapper.unmount()
  })
})

describe('Quick actions', () => {
  it('renders the four inspired labels', () => {
    const wrapper = mount(QuickActions)
    for (const label of ['Generate Ideas', 'Motion Concept', 'Market Analysis', 'Ask Anything']) {
      expect(wrapper.text()).toContain(label)
    }
    wrapper.unmount()
  })

  it('programming prompts prefill the composer (not sent, guardrail intact)', async () => {
    const chat = useChatStore()
    const wrapper = mount(QuickActions)
    await wrapper.get('[data-testid="quick-generate-ideas"]').trigger('click')
    expect(wrapper.emitted('prefill')).toBeTruthy()
    // quick actions never call the backend send directly
    const { sendChatMessage } = await import('../src/services/chatSocket')
    expect(sendChatMessage).not.toHaveBeenCalled()
    expect(chat.messages.length).toBe(0)
    wrapper.unmount()
  })

  it('Ask Anything focuses the composer', async () => {
    const wrapper = mount(QuickActions)
    await wrapper.get('[data-testid="quick-ask-anything"]').trigger('click')
    expect(wrapper.emitted('focus')).toBeTruthy()
    wrapper.unmount()
  })
})
