/// <reference types="vitest" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',  // GAP-P0-001：明确 IPv4，避免 localhost 解析为 IPv6 ::1 导致 ECONNREFUSED
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/tests/setup.ts',
    css: false,
    exclude: ['node_modules', 'dist', 'e2e/**', 'playwright.config.ts'],
  },
})
