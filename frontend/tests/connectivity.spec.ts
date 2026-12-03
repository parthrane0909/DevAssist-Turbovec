/**
 * Connectivity: Vite dev proxy config + same-origin API base + correct
 * endpoint paths + WebSocket proxy. (REQUIREMENT: no CORS, LAN + localhost.)
 */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// --- Vite proxy configuration (read source; no server needed) -------------
const viteSrc = readFileSync(join(process.cwd(), 'vite.config.ts'), 'utf-8')

describe('Vite proxy configuration', () => {
  it('proxies HTTP API endpoints to the backend with changeOrigin', () => {
    for (const ep of ['/status', '/health', '/sessions', '/upload', '/documents']) {
      expect(viteSrc).toContain(`'${ep}'`)
    }
    expect(viteSrc).toContain('http://127.0.0.1:8000')
    expect(viteSrc).toContain('changeOrigin: true')
  })

  it('proxies WebSocket /ws with upgrade support to ws backend', () => {
    expect(viteSrc).toContain("'/ws'")
    expect(viteSrc).toContain('ws://127.0.0.1:8000')
    expect(viteSrc).toContain('ws: true')
  })

  it('does not add an /api prefix (endpoint paths preserved)', () => {
    expect(viteSrc).not.toContain("'/api'")
    expect(viteSrc).not.toContain('/api/status')
  })

  it('serves on all interfaces + allows localhost/LAN', () => {
    expect(viteSrc).toContain("host: '0.0.0.0'")
    expect(viteSrc).toContain('allowedHosts')
  })
})

// --- API base URL construction --------------------------------------------
describe('API base URL construction', () => {
  it('same-origin .env uses empty VITE_API_BASE_URL', () => {
    const env = readFileSync(join(process.cwd(), '.env.example'), 'utf-8')
    expect(env).toMatch(/VITE_API_BASE_URL=\s*$/m)
  })

  it('api.ts trims trailing slash + adds no /api prefix + same-origin default', () => {
    const src = readFileSync(join(process.cwd(), 'src/services/api.ts'), 'utf-8')
    expect(src).toContain("import.meta.env.VITE_API_BASE_URL ?? ''")
    expect(src).toContain(".replace(/\\/+$/, '')")
    expect(src).not.toContain('/api/')
    // correct endpoint paths
    expect(src).toContain("'/status'")
    expect(src).toContain("'/sessions'")
    expect(src).toContain("'/upload'")
    expect(src).toContain('/documents')
    expect(src).toContain('/ws/chat')
  })

  it('websocketUrl builds same-origin ws:// when API_BASE empty', () => {
    const src = readFileSync(join(process.cwd(), 'src/services/api.ts'), 'utf-8')
    expect(src).toContain('window.location.host')
    expect(src).toContain("window.location.protocol === 'https:' ? 'wss:' : 'ws:'")
    expect(src).toContain('/ws/chat?session_id=')
  })
})
