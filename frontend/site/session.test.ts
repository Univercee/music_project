import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { rememberSession } from '../src/shared/api/sessionHint';

import { greet } from './session';

beforeEach(() => {
  document.body.innerHTML = `
    <a data-visitor href="/login">Sign in</a>
    <a data-member href="/learn" hidden>Continue</a>`;
});

afterEach(() => {
  rememberSession(null);
  document.body.innerHTML = '';
});

const shown = () =>
  [...document.querySelectorAll<HTMLElement>('a')].filter((link) => !link.hidden).map((link) => link.textContent);

describe('the greeting of the static page', () => {
  it('offers to sign in to somebody who has not', () => {
    greet();
    expect(shown()).toEqual(['Sign in']);
  });

  it('offers to continue to an account the application signed in, at the same address', () => {
    // What the application writes when a session starts (src/shared/api/sessionHint.ts).
    rememberSession('account');
    greet();
    expect(shown()).toEqual(['Continue']);
  });

  it('still offers a guest to sign in: what it did is kept only then', () => {
    rememberSession('guest');
    greet();
    expect(shown()).toEqual(['Sign in']);
  });
});
