import { afterEach, describe, expect, it } from 'vitest';

import { setSite } from '@/shared/lib/site';

import { rememberSession } from './sessionHint';

/** What the page writes into document.cookie, as the browser is asked to keep it. */
function written(run: () => void): string[] {
  const descriptor = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie')!;
  const asked: string[] = [];
  Object.defineProperty(document, 'cookie', {
    configurable: true,
    get: () => descriptor.get!.call(document) as string,
    set: (value: string) => {
      asked.push(value);
    },
  });
  try {
    run();
  } finally {
    delete (document as { cookie?: string }).cookie;
  }
  return asked;
}

afterEach(() => {
  setSite(null);
  rememberSession(null);
  localStorage.clear();
});

// What the flag means and who reads it: src/app/parts.test.tsx and site/session.test.ts.
describe('the cookie of the flag that a session may exist', () => {
  it('is for this address alone when the installation is at one', () => {
    const [cookie] = written(() => rememberSession('account'));
    expect(cookie).toMatch(/^easymusic_signed_in=1; Path=\/; Max-Age=\d+; SameSite=Lax$/);
  });

  it('is for the whole domain when the parts have hosts of their own', () => {
    setSite({
      subdomains: true,
      home: 'https://example.com',
      app: 'https://app.example.com',
      admin: 'https://admin.example.com',
      dev: 'https://dev.example.com',
    });
    const [cookie] = written(() => rememberSession('account'));
    expect(cookie).toMatch(/^easymusic_signed_in=1; Domain=example\.com; Path=\/; Max-Age=\d+; SameSite=Lax$/);
    const [cleared] = written(() => rememberSession(null));
    expect(cleared).toMatch(/^easymusic_signed_in=; Domain=example\.com; Path=\/; Max-Age=0;/);
  });
});
