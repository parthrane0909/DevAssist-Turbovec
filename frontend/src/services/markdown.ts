/**
 * Markdown pipeline: markdown-it (render) → highlight.js (code) →
 * DOMPurify (sanitize). Nothing reaches the DOM unsanitized.
 *
 * Raw HTML embedded in Markdown is not rendered at all (`html: false`);
 * DOMPurify is a second, independent line of defense.
 */

import DOMPurify from 'dompurify'
import hljs from 'highlight.js/lib/core'
import type { LanguageFn } from 'highlight.js'
import MarkdownIt from 'markdown-it'

import bash from 'highlight.js/lib/languages/bash'
import c from 'highlight.js/lib/languages/c'
import cpp from 'highlight.js/lib/languages/cpp'
import csharp from 'highlight.js/lib/languages/csharp'
import css from 'highlight.js/lib/languages/css'
import diff from 'highlight.js/lib/languages/diff'
import go from 'highlight.js/lib/languages/go'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import markdown from 'highlight.js/lib/languages/markdown'
import php from 'highlight.js/lib/languages/php'
import plaintext from 'highlight.js/lib/languages/plaintext'
import python from 'highlight.js/lib/languages/python'
import ruby from 'highlight.js/lib/languages/ruby'
import rust from 'highlight.js/lib/languages/rust'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'

const LANGUAGES: Record<string, LanguageFn> = {
  bash,
  c,
  cpp,
  csharp,
  cs: csharp,
  'c#': csharp,
  css,
  diff,
  go,
  java,
  javascript,
  js: javascript,
  json,
  markdown,
  md: markdown,
  php,
  plaintext,
  text: plaintext,
  python,
  py: python,
  ruby,
  rust,
  sql,
  typescript,
  ts: typescript,
  xml,
  html: xml,
  yaml,
  yml: yaml,
}

for (const [name, definition] of Object.entries(LANGUAGES)) {
  hljs.registerLanguage(name, definition)
}

const markdownParser = new MarkdownIt({
  html: false, // never interpret raw HTML from messages/documents
  linkify: true,
  breaks: true,
  highlight: (code: string, language: string): string => {
    const safeLanguage = language?.trim()
    if (safeLanguage && hljs.getLanguage(safeLanguage)) {
      try {
        const highlighted = hljs.highlight(code, {
          language: safeLanguage,
          ignoreIllegals: true,
        })
        return `<pre class="hljs"><code class="language-${safeLanguage}">${highlighted.value}</code></pre>`
      } catch {
        // fall through to the escaped plain block below
      }
    }
    const escaped = markdownParser.utils.escapeHtml(code)
    return `<pre class="hljs"><code>${escaped}</code></pre>`
  },
})

const PURIFY_CONFIG = {
  USE_PROFILES: { html: true },
  FORBID_TAGS: ['style', 'form', 'input', 'button'],
  FORBID_ATTR: ['style', 'onerror', 'onclick', 'onload'],
}

/** Render Markdown text to sanitized HTML safe for `v-html`. */
export function renderMarkdown(text: string): string {
  const raw = markdownParser.render(text)
  return DOMPurify.sanitize(raw, PURIFY_CONFIG)
}

/** Highlight a raw code string (used by tests to verify hljs integration). */
export function highlightCode(code: string, language: string): string {
  return hljs.highlight(code, { language, ignoreIllegals: true }).value
}
