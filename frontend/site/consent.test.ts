import { afterEach, describe, expect, it, vi } from 'vitest';

import { Analytics } from '../src/shared/lib/analytics/index';
import type { AnalyticsProvider, Counter } from '../src/shared/lib/analytics/provider';
import { forgetConsent, readConsent, rememberConsent } from '../src/shared/lib/analytics/consent';

import { askConsent } from './consent';

const BANNER = `
  <section data-consent hidden>
    <button data-consent-accept>Accept</button>
    <button data-consent-necessary>Only necessary</button>
  </section>
  <button data-consent-reset>Change</button>`;

function counted(configured: boolean) {
  const counter: Counter = { page: vi.fn(), goal: vi.fn() };
  const provider: AnalyticsProvider = { name: 'yandexMetrika', start: () => counter };
  const config = configured ? { yandexMetrika: { id: 1, webvisor: false } } : null;
  return { counter, analytics: new Analytics(() => config, readConsent, [provider]) };
}

const banner = () => document.querySelector<HTMLElement>('[data-consent]')!;

afterEach(() => {
  document.body.innerHTML = '';
  forgetConsent();
});

describe('the question about cookies on the static pages', () => {
  it('stays hidden where the page has no counter', () => {
    document.body.innerHTML = BANNER;
    askConsent(counted(false).analytics);
    expect(banner().hidden).toBe(true);
  });

  it('is shown until answered, and "accept" counts the page', () => {
    document.body.innerHTML = BANNER;
    const { analytics, counter } = counted(true);
    askConsent(analytics);
    expect(banner().hidden).toBe(false);
    expect(counter.page).not.toHaveBeenCalled();
    document.querySelector<HTMLElement>('[data-consent-accept]')!.click();
    expect(readConsent()).toBe('all');
    expect(banner().hidden).toBe(true);
    expect(counter.page).toHaveBeenCalledTimes(1);
  });

  it('is not asked again once answered in the application, which counts at once', () => {
    rememberConsent('all');
    document.body.innerHTML = BANNER;
    const { analytics, counter } = counted(true);
    askConsent(analytics);
    expect(banner().hidden).toBe(true);
    expect(counter.page).toHaveBeenCalledTimes(1);
  });

  it('"only necessary" counts nothing', () => {
    document.body.innerHTML = BANNER;
    const { analytics, counter } = counted(true);
    askConsent(analytics);
    document.querySelector<HTMLElement>('[data-consent-necessary]')!.click();
    expect(readConsent()).toBe('necessary');
    expect(counter.page).not.toHaveBeenCalled();
  });
});
