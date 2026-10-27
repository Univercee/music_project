import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end tests of an installation whose parts have hosts of their own: the
 * front, `app.`, `admin.` and `dev.` (docker-compose.hosts.yml). They run against a
 * stack of their own, started from .env.e2e with .env.e2e-hosts over it, as README.md
 * describes under
 * "Сквозные тесты":
 *
 *   pnpm e2e:hosts
 *
 * The hosts are subdomains of `easymusic.localhost`, which browsers resolve to this
 * machine by themselves. The tools around the browser do not (not on every system),
 * so what the tests ask the API directly goes to 127.0.0.1 and names the host it
 * means; the browser uses the names, as a person would.
 */
const PORT = process.env.E2E_HOSTS_PORT ?? '8091';
const DOMAIN = `easymusic.localhost:${PORT}`;

// For the helpers shared with the other tests (e2e/helpers.ts, e2e/global-setup.ts).
process.env.E2E_API_URL ??= `http://127.0.0.1:${PORT}`;
process.env.E2E_API_HOST ??= DOMAIN;
process.env.E2E_MAIL_URL ??= 'http://localhost:8027';
process.env.E2E_STACK ??=
  'docker compose -p easymusic-hosts --env-file .env.e2e --env-file .env.e2e-hosts -f docker-compose.prod.yml -f docker-compose.hosts.yml -f docker-compose.e2e.yml';

export default defineConfig({
  testDir: './e2e/hosts',
  globalSetup: './e2e/global-setup.ts',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never', outputFolder: 'playwright-report-hosts' }]] : 'list',
  use: {
    // The front: where people sign in, and where a bare path leads.
    baseURL: `http://${DOMAIN}`,
    locale: 'en-US',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], channel: process.env.E2E_CHANNEL },
    },
  ],
});
