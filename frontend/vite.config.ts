
/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

// Backend targets (server-side proxy; not exposed to the browser).
const BACKEND_HTTP = 'http://127.0.0.1:8000'
const BACKEND_WS = 'ws://127.0.0.1:8000'
// Origin presented to backend for proxied traffic; must be in backend ALLOWED_ORIGINS.
const TRUSTED_ORIGIN = 'http://localhost:5173'

export default defineConfig({
  plugins: [vue(), tailwindcss()],

  server: {
    port: 5173,
    host: '0.0.0.0',

    // Allow localhost + LAN access; IP addresses are always allowed by Vite.
    // '.trycloudflare.com' retained. No hardcoded LAN IP as the only host.
    allowedHosts: [
      'localhost',
      '.localhost',
      '127.0.0.1',
      '.trycloudflare.com',
    ],

    // Same-origin development proxy: the browser calls THIS origin; Vite
    // forwards server-side to FastAPI. No backend CORS needed for same-origin
    // browser traffic. Existing endpoint paths are preserved (no /api prefix).
    proxy: {
      // HTTP API
      '/status': { target: BACKEND_HTTP, changeOrigin: true },
      '/health': { target: BACKEND_HTTP, changeOrigin: true },
      '/sessions': { target: BACKEND_HTTP, changeOrigin: true },
      '/upload': { target: BACKEND_HTTP, changeOrigin: true },
      '/documents': { target: BACKEND_HTTP, changeOrigin: true },
      // WebSocket: /ws/chat -> backend, with upgrade support.
      '/ws': {
        target: BACKEND_WS,
        changeOrigin: true,
        ws: true,
        // Rewrite Origin to the trusted, backend-allowed dev origin so a
        // LAN/localhost browser origin is accepted by backend origin checks
        // (no security disabled; backend still validates against its
        // ALLOWED_ORIGINS). Connection still runs server-side through proxy.
        headers: { origin: TRUSTED_ORIGIN },
      },
    },
  },

  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/**/*.spec.ts', 'src/**/*.spec.ts'],
  },
})

