import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end tests run against a running stack, not against mocks. They create
 * accounts and edit content, so the stack must be their own: a throwaway one,
 * started as described under "Сквозные тесты" in README.md. They refuse to run
 * against a stack that already has accounts (see e2e/global-setup.ts).
 *
 *   pnpm e2e                                   # http://localhost:8090
 *   E2E_BASE_URL=http://localhost:9090 pnpm e2e
 *
 * By default Playwright's own Chromium is used (`pnpm exec playwright install chromium`).
 * To use a browser already installed on the machine instead:
 *
 *   E2E_CHANNEL=msedge pnpm e2e                # or "chrome"
 */
export default defineConfig({
  testDir: './e2e',
  // The tests of hosts have a stack and a configuration of their own.
  testIgnore: '**/hosts/**',
  globalSetup: './e2e/global-setup.ts',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    // Not the development stack's port: a bare `pnpm e2e` must never touch it.
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8090',
    locale: 'en-US',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        channel: process.env.E2E_CHANNEL,
        // Tests start sound without a real click on a physical device.
        launchOptions: { args: ['--autoplay-policy=no-user-gesture-required'] },
      },
    },
  ],
});
