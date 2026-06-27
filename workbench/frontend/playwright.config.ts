import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  use: {
    baseURL: 'http://localhost:5174',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
  ],
  webServer: [
    {
      command: 'cd ../backend && PYTHONPATH=. ../../.venv/bin/python -m e2e_profile',
      port: 8000,
      timeout: 60_000,
      reuseExistingServer: true,
    },
    {
      command: 'npm run dev -- --port 5174',
      port: 5174,
      timeout: 60_000,
      reuseExistingServer: true,
    },
  ],
})
