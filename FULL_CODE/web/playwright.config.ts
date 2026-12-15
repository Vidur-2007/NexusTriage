import { defineConfig, devices } from '@playwright/test'

// Part D spec "Tests": one end-to-end flow. Against mocks by default; E2E_REAL=1 uses the real API.
const real = process.env.E2E_REAL === '1'

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: { baseURL: 'http://localhost:5173', trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: real ? 'npm run dev:real' : 'npm run dev',
    url: 'http://localhost:5173',
    reuseExistingServer: !process.env.CI,
  },
})
