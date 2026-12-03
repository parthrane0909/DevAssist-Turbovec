/** Unit tests: chat input, send-button disabled state and submit handling. */

import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const { sendMock } = vi.hoisted(() => ({ sendMock: vi.fn(() => true) }))

vi.mock('../src/services/chatSocket', () => ({
  sendChatMessage: sendMock,
  connect: vi.fn(),
  disconnect: vi.fn(),
  resetSocketForTests: vi.fn(),
}))

import ChatInput from '../src/components/ChatInput.vue'
import { useChatStore } from '../src/stores/chatStore'

function mountInput() {
  return mount(ChatInput, { attachTo: document.body })
}

describe('ChatInput', () => {
  let chat: ReturnType<typeof useChatStore>

  beforeEach(() => {
    setActivePinia(createPinia())
    chat = useChatStore()
    sendMock.mockClear()
    sendMock.mockReturnValue(true)
  })

  it('renders a textarea and a send button', () => {
    const wrapper = mountInput()
    expect(wrapper.find('[data-testid="chat-input"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="send-button"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('disables send while the input is empty', async () => {
    const wrapper = mountInput()
    const button = wrapper.get<HTMLButtonElement>('[data-testid="send-button"]')
    expect(button.attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="chat-input"]').setValue('hello')
    expect(button.attributes('disabled')).toBeUndefined()
    wrapper.unmount()
  })

  it('disables send while a generation is active', async () => {
    const wrapper = mountInput()
    await wrapper.get('[data-testid="chat-input"]').setValue('hello')
    chat.setGenerating(true)
    await wrapper.vm.$nextTick()
    expect(wrapper.get<HTMLButtonElement>('[data-testid="send-button"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('does not submit while generating', async () => {
    const wrapper = mountInput()
    await wrapper.get('[data-testid="chat-input"]').setValue('hello')
    chat.setGenerating(true)
    await wrapper.get('[data-testid="send-button"]').trigger('click')
    expect(sendMock).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('sends the trimmed draft and clears it', async () => {
    const wrapper = mountInput()
    const input = wrapper.get('[data-testid="chat-input"]')
    await input.setValue('  how do I sort?  ')
    await wrapper.get('[data-testid="send-button"]').trigger('click')
    expect(sendMock).toHaveBeenCalledWith('how do I sort?')
    expect((input.element as HTMLTextAreaElement).value).toBe('')
    wrapper.unmount()
  })

  it('does not submit whitespace-only input', async () => {
    const wrapper = mountInput()
    await wrapper.get('[data-testid="chat-input"]').setValue('   ')
    await wrapper.get('[data-testid="send-button"]').trigger('click')
    expect(sendMock).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('submits on Enter and keeps the draft on Shift+Enter', async () => {
    const wrapper = mountInput()
    const input = wrapper.get('[data-testid="chat-input"]')
    await input.setValue('multiline question')

    await input.trigger('keydown', { key: 'Enter', shiftKey: true })
    expect(sendMock).not.toHaveBeenCalled()

    await input.trigger('keydown', { key: 'Enter' })
    expect(sendMock).toHaveBeenCalledWith('multiline question')
    wrapper.unmount()
  })

  it('keeps the draft when the socket rejects the message', async () => {
    sendMock.mockReturnValue(false)
    const wrapper = mountInput()
    const input = wrapper.get('[data-testid="chat-input"]')
    await input.setValue('important draft')
    await wrapper.get('[data-testid="send-button"]').trigger('click')
    expect((input.element as HTMLTextAreaElement).value).toBe('important draft')
    wrapper.unmount()
  })

  it('shows the generating label while busy', async () => {
    const wrapper = mountInput()
    chat.setGenerating(true)
    await wrapper.vm.$nextTick()
    expect(wrapper.get('[data-testid="send-button"]').text()).toBe('Generating…')
    wrapper.unmount()
  })
})
