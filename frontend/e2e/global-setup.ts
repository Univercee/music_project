import { request, type APIRequestContext, type FullConfig } from '@playwright/test';

import { ADMIN, API, PASSWORD } from './helpers';

const NOT_OURS =
  'End-to-end tests create accounts and edit content: run them against a stack of their ' +
  'own, never against one that holds real data. See "Сквозные тесты" in README.md.';

/** The role of the tests' admin account on the stack. Creates the account if it can be the admin. */
async function adminRole(api: APIRequestContext, baseURL: string | undefined): Promise<string> {
  const credentials = { email: ADMIN, password: PASSWORD };
  let response = await api.post(`${API}/auth/login`, { data: credentials });
  if (response.status() === 401) {
    // Not here yet. It may only be created as the stack's very first account;
    // asking first means a stack that is not ours is left exactly as it was.
    const setup = await api.get(`${API}/auth/setup`);
    if (!setup.ok()) throw new Error(`${baseURL} is not answering (HTTP ${setup.status()})`);
    if (((await setup.json()) as { hasAccounts: boolean }).hasAccounts) {
      throw new Error(`${baseURL} already has accounts, and ${ADMIN} is not one of them.\n${NOT_OURS}`);
    }
    response = await api.post(`${API}/auth/register`, {
      data: { ...credentials, displayName: 'E2E Admin', locale: 'en' },
    });
  }
  if (!response.ok()) {
    throw new Error(`${baseURL} did not accept the admin account (HTTP ${response.status()})`);
  }
  return ((await response.json()) as { user: { role: string } }).user.role;
}

/**
 * Runs once before the tests: makes sure the stack has its administrator.
 *
 * The first account of an installation becomes its admin. Registering this one
 * before any test does keeps every account the tests create an ordinary learner,
 * and gives the admin tests someone to sign in as.
 *
 * That only works on a stack that is the tests' own, so anything else stops the
 * run here, with an explanation and without having changed that stack.
 */
export default async function globalSetup(config: FullConfig): Promise<void> {
  const baseURL = config.projects[0]?.use.baseURL;
  const api = await request.newContext({ baseURL });
  try {
    if ((await adminRole(api, baseURL)) !== 'admin') {
      throw new Error(`${ADMIN} exists on ${baseURL} but is not its admin.\n${NOT_OURS}`);
    }
  } finally {
    await api.dispose();
  }
}
