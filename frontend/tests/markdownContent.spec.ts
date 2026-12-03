/** MarkdownContent: sanitized rendering + real copy-code button (post-sanitize). */
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import MarkdownContent from '../src/components/MarkdownContent.vue'

describe('MarkdownContent', () => {
  it('sanitizes output and injects a real copy button per code block', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText } })

    const wrapper = mount(MarkdownContent, {
      props: { content: '```python\nprint("hi")\n```' },
      attachTo: document.body,
    })
    await wrapper.vm.$nextTick()
    await new Promise((r) => setTimeout(r, 0))
    await wrapper.vm.$nextTick()

    const btn = wrapper.element.querySelector('button.copy-btn') as HTMLButtonElement
    expect(btn).toBeTruthy()
    expect(btn.textContent).toBe('Copy')
    // language label when known
    expect(wrapper.element.querySelector('.code-lang')?.textContent).toBe('python')

    btn.click()
    await new Promise((r) => setTimeout(r, 0))
    // copies EXACT code content, not labels
    expect(writeText).toHaveBeenCalledWith('print("hi")\n')
    expect(btn.textContent).toBe('Copied!')
  })

  it('does not render raw HTML / scripts', async () => {
    const wrapper = mount(MarkdownContent, {
      props: { content: '<script>window.__x=1</script><img src=x onerror=alert(1)>ok' },
      attachTo: document.body,
    })
    await wrapper.vm.$nextTick()
    expect(wrapper.element.querySelector('script')).toBeFalsy()
    expect(wrapper.element.querySelector('img[onerror]')).toBeFalsy()
  })
})
