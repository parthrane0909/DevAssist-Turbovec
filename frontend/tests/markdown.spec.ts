/** Unit tests: Markdown rendering, syntax highlighting and sanitization. */

import { describe, expect, it } from 'vitest'

import { highlightCode, renderMarkdown } from '../src/services/markdown'

describe('renderMarkdown', () => {
  it('renders headings, paragraphs and emphasis', () => {
    const html = renderMarkdown('# Title\n\nSome **bold** text.')
    expect(html).toContain('<h1>')
    expect(html).toContain('<strong>bold</strong>')
    expect(html).toContain('<p>')
  })

  it('renders ordered and unordered lists', () => {
    const html = renderMarkdown('- one\n- two\n\n1. first\n2. second')
    expect(html).toContain('<ul>')
    expect(html).toContain('<ol>')
    expect(html).toContain('<li>')
  })

  it('renders inline code and fenced code blocks', () => {
    const html = renderMarkdown('Use `map()` here.\n\n```js\nconst x = 1;\n```')
    expect(html).toContain('<code>map()</code>')
    expect(html).toContain('language-js')
    expect(html).toContain('<pre')
  })

  it('renders tables and links', () => {
    const html = renderMarkdown('| a | b |\n| - | - |\n| 1 | 2 |\n\n[docs](https://example.com)')
    expect(html).toContain('<table>')
    expect(html).toContain('<a href="https://example.com"')
  })

  it('adds highlight.js classes to highlighted code', () => {
    const html = renderMarkdown('```python\ndef greet():\n    pass\n```')
    expect(html).toContain('hljs-')
    expect(html).toContain('language-python')
  })

  it('escapes unknown language fences instead of failing', () => {
    const html = renderMarkdown('```not-a-language\nplain content\n```')
    expect(html).toContain('<pre')
    expect(html).toContain('plain content')
  })
})

describe('sanitization', () => {
  it('escapes script tags from message content instead of executing them', () => {
    const html = renderMarkdown('hello <script>alert("xss")</script>')
    expect(html).not.toContain('<script>') // no executable element
    expect(html).toContain('&lt;script&gt;') // rendered as inert text
  })

  it('never emits executable images or inline handlers', () => {
    const html = renderMarkdown('<img src=x onerror="alert(1)">')
    expect(html).not.toContain('<img') // no element at all
  })

  it('drops javascript: URLs in links', () => {
    const html = renderMarkdown('[click](javascript:alert(1))')
    expect(html).not.toContain('href="javascript:')
  })

  it('does not create elements from raw HTML in messages', () => {
    const html = renderMarkdown('<div onclick="evil()">text</div>')
    expect(html).not.toContain('<div')
  })

  it('DOMPurify strips handlers even on allowed elements', async () => {
    const { default: DOMPurify } = await import('dompurify')
    const dirty = '<p onclick="evil()">text</p><script>evil()</script>'
    const clean = DOMPurify.sanitize(dirty)
    expect(clean).toContain('<p>')
    expect(clean).not.toContain('onclick')
    expect(clean).not.toContain('<script>')
  })
})

describe('highlightCode', () => {
  it('produces highlighted markup for a known language', () => {
    const result = highlightCode('const value = 42;', 'javascript')
    expect(result).toContain('hljs-')
  })

  it('throws for an unknown language (callers must check first)', () => {
    expect(() => highlightCode('x', 'nope')).toThrow()
  })
})
