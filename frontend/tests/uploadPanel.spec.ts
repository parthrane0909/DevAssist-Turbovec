/** Unit tests: upload interaction and per-file status display. */

import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import UploadPanel from '../src/components/UploadPanel.vue'
import { useChatStore } from '../src/stores/chatStore'

type FetchMock = ReturnType<typeof vi.fn>

function okResponse(payload: unknown) {
  return { ok: true, status: 200, json: async () => payload } as Response
}

function errorResponse(status: number, detail: string, code: string) {
  return { ok: false, status, json: async () => ({ detail, code }) } as Response
}

async function pickFiles(wrapper: ReturnType<typeof mount>, files: File[]) {
  const input = wrapper.get('[data-testid="file-input"]')
  Object.defineProperty(input.element, 'files', { value: files, configurable: true })
  await input.trigger('change')
}

describe('UploadPanel', () => {
  let chat: ReturnType<typeof useChatStore>
  let fetchMock: FetchMock

  beforeEach(() => {
    setActivePinia(createPinia())
    chat = useChatStore()
    chat.setSession('session-1')
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('documents the supported formats and size limit', () => {
    const wrapper = mount(UploadPanel)
    expect(wrapper.text()).toContain('PDF, TXT, Markdown')
    expect(wrapper.text()).toContain('5 MB')
    wrapper.unmount()
  })

  it('accepts a valid txt upload and shows chunk count', async () => {
    fetchMock.mockResolvedValue(
      okResponse({
        status: 'success',
        chunks_processed: 4,
        filename: 'notes.txt',
        document_id: 'doc-1',
      }),
    )
    const wrapper = mount(UploadPanel)
    await pickFiles(wrapper, [new File(['hello world'], 'notes.txt', { type: 'text/plain' })])

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toContain('/upload')
    expect(init.method).toBe('POST')
    expect(init.body).toBeInstanceOf(FormData)

    await vi.waitFor(() => {
      expect(wrapper.get('[data-testid="upload-status-notes.txt"]').text()).toContain('4 chunks')
    })
    expect(chat.documents).toHaveLength(1)
    expect(chat.documents[0]).toMatchObject({ documentId: 'doc-1', chunksProcessed: 4 })
    wrapper.unmount()
  })

  it('rejects unsupported extensions without calling the backend', async () => {
    const wrapper = mount(UploadPanel)
    await pickFiles(wrapper, [new File(['MZ'], 'malware.exe')])
    expect(fetchMock).not.toHaveBeenCalled()
    expect(
      wrapper.get('[data-testid="upload-status-malware.exe"]').text(),
    ).toContain('Unsupported file type')
    wrapper.unmount()
  })

  it('rejects files above the 5 MB limit without calling the backend', async () => {
    const wrapper = mount(UploadPanel)
    const big = new File(['x'], 'huge.txt')
    Object.defineProperty(big, 'size', { value: 6 * 1024 * 1024 })
    await pickFiles(wrapper, [big])
    expect(fetchMock).not.toHaveBeenCalled()
    expect(wrapper.get('[data-testid="upload-status-huge.txt"]').text()).toContain(
      'exceeds the 5 MB limit',
    )
    wrapper.unmount()
  })

  it('surfaces backend rejections as an error status', async () => {
    fetchMock.mockResolvedValue(
      errorResponse(422, 'The PDF file is malformed and could not be read.', 'extraction_failed'),
    )
    const wrapper = mount(UploadPanel)
    await pickFiles(wrapper, [new File(['%PDF-'], 'broken.pdf', { type: 'application/pdf' })])

    await vi.waitFor(() => {
      expect(
        wrapper.get('[data-testid="upload-status-broken.pdf"]').text(),
      ).toContain('malformed')
    })
    expect(chat.documents).toHaveLength(0)
    wrapper.unmount()
  })

  it('shows an error when the backend is unreachable', async () => {
    fetchMock.mockRejectedValue(new TypeError('network down'))
    const wrapper = mount(UploadPanel)
    await pickFiles(wrapper, [new File(['hi'], 'notes.txt')])

    await vi.waitFor(() => {
      expect(wrapper.get('[data-testid="upload-status-notes.txt"]').text()).toContain(
        'Could not reach the server',
      )
    })
    wrapper.unmount()
  })
})
