import { describe, expect, it, vi } from 'vitest';

import { createErrorReporter, errorReportingDsn, onThisOrigin, withoutQuery, type Tracker } from './errorReporting';

function tracker() {
  const captured: { error: unknown; context: unknown }[] = [];
  const users: unknown[] = [];
  const instance: Tracker = {
    captureException: (error, context) => void captured.push({ error, context }),
    setUser: (user) => void users.push(user),
  };
  return { instance, captured, users };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

describe('reporting errors of the browser', () => {
  it('loads nothing and sends nothing without an address', async () => {
    const load = vi.fn();
    for (const dsn of [undefined, '', '   ']) {
      const reporter = createErrorReporter({ dsn }, load);
      expect(reporter.enabled).toBe(false);
      reporter.start();
      reporter.report(new Error('boom'));
      reporter.noteUser({ id: 'u1', role: 'student' });
    }
    await settle();
    expect(load).not.toHaveBeenCalled();
  });

  it('loads the tracker once, with the build and the environment', async () => {
    const { instance } = tracker();
    const load = vi.fn(async () => instance);
    const reporter = createErrorReporter({ dsn: 'https://key@example.com/2', release: 'build-7', environment: 'production' }, load);
    expect(reporter.enabled).toBe(true);
    reporter.start();
    reporter.start();
    await settle();
    expect(load).toHaveBeenCalledExactlyOnceWith({ dsn: 'https://key@example.com/2', release: 'build-7', environment: 'production' });
  });

  it('keeps what goes wrong while the tracker loads, and sends it once it is there', async () => {
    const { instance, captured, users } = tracker();
    let ready: (value: Tracker) => void = () => undefined;
    const reporter = createErrorReporter({ dsn: 'https://key@example.com/2' }, () => new Promise((resolve) => (ready = resolve)));
    reporter.start();
    const early = new Error('before the tracker');
    reporter.report(early, 'page');
    reporter.noteUser({ id: 'u1', role: 'teacher' });
    expect(captured).toEqual([]);

    ready(instance);
    await settle();
    expect(captured).toEqual([{ error: early, context: { tags: { where: 'page' } } }]);
    expect(users).toEqual([{ id: 'u1', role: 'teacher' }]);

    const late = new Error('after');
    reporter.report(late);
    expect(captured[1]).toEqual({ error: late, context: undefined });
  });

  it('keeps only so many early errors: a page that fails in a loop is one problem', async () => {
    const { instance, captured } = tracker();
    let ready: (value: Tracker) => void = () => undefined;
    const reporter = createErrorReporter({ dsn: 'https://key@example.com/2' }, () => new Promise((resolve) => (ready = resolve)));
    reporter.start();
    for (let index = 0; index < 100; index += 1) reporter.report(new Error(String(index)));
    ready(instance);
    await settle();
    expect(captured).toHaveLength(20);
  });

  it('says whose session it is by id and role, and forgets them when it ends', async () => {
    const { instance, users } = tracker();
    const reporter = createErrorReporter({ dsn: 'https://key@example.com/2' }, async () => instance);
    reporter.start();
    await settle();
    // Whatever else the account object holds stays in the application.
    reporter.noteUser({ id: 'u1', role: 'admin', email: 'anna@example.com' } as never);
    reporter.noteUser(null);
    expect(users).toEqual([null, { id: 'u1', role: 'admin' }, null]);
  });

  it('never lets a tracker that fails to load break the application', async () => {
    const reporter = createErrorReporter({ dsn: 'https://key@example.com/2' }, () => Promise.reject(new Error('blocked')));
    reporter.start();
    await settle();
    expect(() => reporter.report(new Error('boom'))).not.toThrow();
  });

  it('cuts an address at its query: what was typed may be there', () => {
    expect(withoutQuery('https://learn.example.com/glossary?q=secret#term')).toBe('https://learn.example.com/glossary');
    expect(withoutQuery('/lessons/1#step')).toBe('/lessons/1');
    expect(withoutQuery('/plain')).toBe('/plain');
  });
});

describe('the address errors go to', () => {
  const at = (host: string) => ({ protocol: 'https:', host, hostname: host.split(':')[0]! }) as Location;

  it('is moved to the origin of the page, which is all its content policy lets it reach', () => {
    expect(onThisOrigin('http://key@localhost:8080/2', at('app.easymusic.online'))).toBe(
      'https://key@app.easymusic.online/2',
    );
    expect(onThisOrigin('https://key@easymusic.online/2', at('app.easymusic.online'))).toBe(
      'https://key@app.easymusic.online/2',
    );
  });

  it('stays as it is on a developer machine, and when there is none', () => {
    expect(onThisOrigin('http://key@localhost:8092/2', at('localhost:5173'))).toBe('http://key@localhost:8092/2');
    expect(onThisOrigin(undefined, at('app.easymusic.online'))).toBeUndefined();
    expect(onThisOrigin('not a dsn', at('app.easymusic.online'))).toBe('not a dsn');
  });

  it('is the one the installation tells the page at start, so it needs no new build', () => {
    window.__EASYMUSIC__ = { errorReportingDsn: 'https://key@easymusic.test/2' };
    expect(errorReportingDsn()).toBe('https://key@easymusic.test/2');
  });

  it('is none when the installation says none, and no build gave one either', () => {
    window.__EASYMUSIC__ = {};
    expect(errorReportingDsn()).toBe(import.meta.env.VITE_ERROR_REPORTING_DSN);
    delete window.__EASYMUSIC__;
    expect(errorReportingDsn()).toBe(import.meta.env.VITE_ERROR_REPORTING_DSN);
  });
});
