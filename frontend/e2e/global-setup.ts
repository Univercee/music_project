import { request, type APIRequestContext, type FullConfig } from '@playwright/test';

import { API, AUTHOR, confirmEmail, ROOT } from './helpers';

const NOT_OURS =
  'End-to-end tests create accounts and edit content: run them against a stack of their ' +
  'own, never against one that holds real data. See "Сквозные тесты" in README.md.';

/**
 * Make sure one of the accounts the stack starts with can sign in.
 *
 * A stack started from .env.e2e creates it with a known password and mails it a
 * confirmation link, which is opened here. On any other stack the password does
 * not match, and the run stops without having changed anything there.
 */
async function ready(
  api: APIRequestContext,
  baseURL: string | undefined,
  account: { email: string; password: string },
): Promise<void> {
  const signIn = () => api.post(`${API}/auth/login`, { data: account });
  let response = await signIn();
  if (response.status() === 403) {
    const body = (await response.json()) as { error: { code: string } };
    if (body.error.code !== 'email_not_verified') {
      throw new Error(`${account.email} cannot be used on ${baseURL}: ${body.error.code}`);
    }
    await confirmEmail(api, account.email);
    response = await signIn();
  }
  if (response.status() === 401) {
    throw new Error(`${baseURL} does not know the tests' account ${account.email}.\n${NOT_OURS}`);
  }
  if (!response.ok()) {
    throw new Error(`${baseURL} did not let ${account.email} in (HTTP ${response.status()})`);
  }
}

/**
 * Runs once before the tests: confirms the e-mail of the root account and of the
 * author of the official course, so that the tests can sign in as them.
 */
export default async function globalSetup(config: FullConfig): Promise<void> {
  // The API is asked at the address the tests are run against, unless the run says
  // another way to reach it: hosts that only a browser can resolve are reached by
  // number, and named in the request (playwright.hosts.config.ts).
  const baseURL = process.env.E2E_API_URL ?? config.projects[0]?.use.baseURL;
  const host = process.env.E2E_API_HOST;
  const api = await request.newContext({
    baseURL,
    ...(host ? { extraHTTPHeaders: { Host: host } } : {}),
  });
  try {
    await ready(api, baseURL, ROOT);
    await ready(api, baseURL, AUTHOR);
  } finally {
    await api.dispose();
  }
}
