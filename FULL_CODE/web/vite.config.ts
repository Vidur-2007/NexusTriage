/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { visualizer } from 'rollup-plugin-visualizer'
import { defineConfig, loadEnv } from 'vite'

// Part D spec "Performance budgets": `npm run build:report` writes the bundle treemap to docs/.
const report = process.env.BUNDLE_REPORT === '1'

export default defineConfig(({ mode }) => {
  // Real mode: the browser calls its own origin and Vite forwards /api (HTTP + WebSocket) to the backend.
  // Same origin means no CORS, and a phone on the LAN (`--host`) reaches the API through this laptop.
  const target = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_URL || 'http://localhost:8000'
  const proxy = { '/api': { target, changeOrigin: true, ws: true } }
  return {
    plugins: [
      react(),
      tailwindcss(),
      report &&
        visualizer({
          filename: '../docs/bundle-report.html',
          gzipSize: true,
          template: 'treemap',
        }),
    ],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: { port: 5173, proxy },
    preview: { port: 5173, proxy },
    build: {
      target: 'es2022',
      chunkSizeWarningLimit: 1200,
      // No manual chunk groups: HeroScene is lazy, so three.js lands in its own chunk on its own. (A rolldown
      // `advancedChunks` group for three also swallowed shared modules and made every route import it.)
    },
    test: {
      globals: true,
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      css: false,
    },
  }
})
