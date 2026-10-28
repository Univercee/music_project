/** Counting visits: only with consent, only where the page names a counter, and nothing private. */
import { afterEach, describe, expect, it, vi } from 'vitest';

import { readAnalyticsConfig, ANALYTICS_ELEMENT, type AnalyticsConfig } from './config';
import { forgetConsent, readConsent, rememberConsent, type Consent } from './consent';
import { Analytics, countedUrl } from './index';
import type { AnalyticsProvider, Counter } from './provider';
import { METRIKA_SCRIPT, yandexMetrika } from './yandexMetrika';

const WHERE = { origin: 'https://app.example.com', pathname: '/anna/solfeggio', search: '' };

function fake() {
  const counter: Counter = { page: vi.fn(), goal: vi.fn() };
  const provider: AnalyticsProvider = { name: 'yandexMetrika', start: vi.fn(() => counter) };
  return { counter, provider };
}

function analyticsWith(config: AnalyticsConfig | null, consent: Consent | null, provider: AnalyticsProvider) {
  return new Analytics(() => config, () => consent, [provider]);
}

const CONFIG: AnalyticsConfig = { yandexMetrika: { id: 1, webvisor: false } };

afterEach(() => {
  document.head.innerHTML = '';
  delete window.ym;
  forgetConsent();
});

describe('what a counter is told of an address', () => {
  it('keeps the language and drops the rest of the query', () => {
    expect(countedUrl({ ...WHERE, search: '?lang=ru&token=secret' })).toBe('https://app.example.com/anna/solfeggio?lang=ru');
    expect(countedUrl({ ...WHERE, pathname: '/verify-email', search: '?token=secret' })).toBe(
      'https://app.example.com/verify-email',
    );
  });

  it('does not name the code of an invitation', () => {
    expect(countedUrl({ ...WHERE, pathname: '/join/AbC123' })).toBe('https://app.example.com/join/_');
  });
});

describe('counting', () => {
  it('starts nothing without consent, or without a counter on the page', () => {
    for (const [config, consent] of [
      [CONFIG, null],
      [CONFIG, 'necessary'],
      [null, 'all'],
    ] as const) {
      const { provider } = fake();
      const analytics = analyticsWith(config, consent, provider);
      analytics.page(WHERE);
      analytics.goal('registered');
      expect(provider.start).not.toHaveBeenCalled();
    }
  });

  it('with consent, counts each page once, and where the visitor came from', () => {
    const { provider, counter } = fake();
    const analytics = analyticsWith(CONFIG, 'all', provider);
    analytics.page(WHERE);
    analytics.page(WHERE);
    analytics.page({ ...WHERE, pathname: '/glossary' });
    analytics.goal('lesson_passed');
    expect(provider.start).toHaveBeenCalledTimes(1);
    expect(counter.page).toHaveBeenCalledTimes(2);
    expect(counter.page).toHaveBeenLastCalledWith('https://app.example.com/glossary', 'https://app.example.com/anna/solfeggio');
    expect(counter.goal).toHaveBeenCalledWith('lesson_passed');
  });

  it('asks the visitor only where the page has a counter', () => {
    expect(analyticsWith(CONFIG, null, fake().provider).configured).toBe(true);
    expect(analyticsWith(null, null, fake().provider).configured).toBe(false);
    expect(analyticsWith({}, null, fake().provider).configured).toBe(false);
  });
});

describe('the counter the server names', () => {
  it('is read from data in the page, and nothing breaks without it', () => {
    expect(readAnalyticsConfig()).toBeNull();
    const data = document.createElement('script');
    data.type = 'application/json';
    data.id = ANALYTICS_ELEMENT;
    data.textContent = '{"yandexMetrika":{"id":42,"webvisor":true}}';
    document.head.append(data);
    expect(readAnalyticsConfig()).toEqual({ yandexMetrika: { id: 42, webvisor: true } });
    data.textContent = '{broken';
    expect(readAnalyticsConfig()).toBeNull();
  });
});

describe('Yandex Metrika', () => {
  it('loads its script once, and queues what is said before it arrives', () => {
    const counter = yandexMetrika.start(CONFIG)!;
    yandexMetrika.start(CONFIG);
    expect(document.querySelectorAll(`script[src="${METRIKA_SCRIPT}"]`)).toHaveLength(1);
    counter.page('https://app.example.com/', undefined);
    counter.goal('registered');
    const calls = window.ym?.a ?? [];
    expect(calls[0]).toEqual([1, 'init', expect.objectContaining({ defer: true, webvisor: false })]);
    expect(calls).toContainEqual([1, 'hit', 'https://app.example.com/', { referer: undefined }]);
    expect(calls).toContainEqual([1, 'reachGoal', 'registered']);
  });

  it('starts nothing when the page names no counter of its', () => {
    expect(yandexMetrika.start({})).toBeNull();
    expect(document.querySelector('script')).toBeNull();
  });
});

describe('the answer about cookies', () => {
  it('is remembered, and forgotten when the visitor asks again', () => {
    expect(readConsent()).toBeNull();
    rememberConsent('necessary');
    expect(readConsent()).toBe('necessary');
    rememberConsent('all');
    expect(readConsent()).toBe('all');
    forgetConsent();
    expect(readConsent()).toBeNull();
    expect(readConsent('easymusic_consent=maybe')).toBeNull();
  });
});
