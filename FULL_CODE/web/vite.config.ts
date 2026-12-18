/// <reference types="vitest/config" />
import { createHash } from 'node:crypto'
import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { visualizer } from 'rollup-plugin-visualizer'
import { defineConfig, loadEnv, type Plugin } from 'vite'

/**
 * Writes dist/precache.json, the app-shell file list public/sw.js caches for the PWA offline shell
 * (Part D spec Wave 3). Hashed names make the version change whenever the build does; no plugin dependency.
 */
function precacheList(): Plugin {
  return {
    name: 'nexus-precache-list',
    apply: 'build',
    generateBundle(_options, bundle) {
      const built = Object.keys(bundle)
        .filter((f) => !f.endsWith('.map') && f !== 'index.html')
        .map((f) => `/${f}`)
        .sort()
      const files = ['/', '/index.html', '/manifest.webmanifest', '/favicon.svg', ...built]
      const version = createHash('sha256').update(files.join('\n')).digest('hex').slice(0, 12)
      this.emitFile({ type: 'asset', fileName: 'precache.json', source: JSON.stringify({ version, files }) })
    },
  }
}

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
      precacheList(),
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
