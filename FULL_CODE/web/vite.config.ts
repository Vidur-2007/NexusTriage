/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { visualizer } from 'rollup-plugin-visualizer'
import { defineConfig } from 'vite'

// Part D spec "Performance budgets": `npm run build:report` writes the bundle treemap to docs/.
const report = process.env.BUNDLE_REPORT === '1'

export default defineConfig({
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
  server: { port: 5173 },
  build: {
    target: 'es2022',
    chunkSizeWarningLimit: 1200,
    rolldownOptions: {
      output: {
        // three.js and friends stay in one lazy chunk that only the landing page loads.
        advancedChunks: {
          groups: [
            { name: 'three', test: /node_modules[\\/](three|@react-three|postprocessing|maath|three-stdlib)/ },
          ],
        },
      },
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
})
