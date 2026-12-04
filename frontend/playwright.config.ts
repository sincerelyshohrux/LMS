import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests against a running stack (`docker compose up -d` and the demo data from
 * `python -m app.cli seed`). They use the Google Chrome already installed on the machine, so
 * no browser download is needed; set E2E_CHANNEL=chromium after `npx playwright install
 * chromium` to use Playwright's own build instead.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    locale: 'uz-UZ',
    timezoneId: 'Asia/Tashkent',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], channel: process.env.E2E_CHANNEL ?? 'chrome' },
    },
    {
      name: 'mobile',
      testMatch: /cabinet\.spec\.ts/,
      use: { ...devices['Pixel 7'], channel: process.env.E2E_CHANNEL ?? 'chrome' },
    },
  ],
})
