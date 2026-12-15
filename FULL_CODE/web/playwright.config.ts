import { defineConfig, devices } from '@playwright/test'

// Part D spec "Tests": one end-to-end flow. Against mocks by default; E2E_REAL=1 uses the real API.
const real = process.env.E2E_REAL === '1'
// The backend's CORS allows only :5173, so the real run uses it; the mock run gets its own port.
const port = real ? 5173 : 5175
const baseURL = `http://localhost:${port}`

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: { baseURL, trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: `${real ? 'npm run dev:real' : 'npm run dev'} -- --port ${port} --strictPort`,
    url: baseURL,
    reuseExistingServer: !process.env.CI,
  },
})
