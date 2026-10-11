import { describe, expect, it } from 'vitest';

import { activeSection, sectionsFor, splitSections } from './navigation';

const everyone = { teacher: false, admin: false, root: false };
const ids = (roles: Partial<typeof everyone>) => sectionsFor({ ...everyone, ...roles }).map((section) => section.id);

describe('the sections of the application', () => {
  it('are those the account has a use for, most used first', () => {
    expect(ids({})).toEqual(['hub', 'history', 'glossary', 'help']);
    expect(ids({ teacher: true })).toEqual(['hub', 'history', 'studio', 'students', 'glossary', 'help']);
    expect(ids({ admin: true, root: true })).toEqual(['hub', 'history', 'moderation', 'access', 'glossary', 'help']);
  });

  it('do not include the settings: those are the account\'s', () => {
    expect(ids({ teacher: true, admin: true, root: true })).not.toContain('settings');
  });

  it('are split between what a device shows and what is left, with nothing in both', () => {
    const sections = sectionsFor({ teacher: true, admin: true, root: true });
    const split = (device: 'desktop' | 'tablet' | 'mobile') => {
      const { shown, more } = splitSections(sections, device);
      return [shown.map((section) => section.id), more.map((section) => section.id)];
    };
    expect(split('desktop')).toEqual([['hub', 'history', 'studio', 'students', 'moderation', 'access', 'glossary', 'help'], []]);
    expect(split('tablet')).toEqual([['hub', 'history', 'studio', 'students'], ['moderation', 'access', 'glossary', 'help']]);
    expect(split('mobile')).toEqual([['hub', 'history', 'studio', 'students', 'moderation'], ['access', 'glossary', 'help']]);
  });

  it('leave nothing over when a device has room for them all', () => {
    const student = sectionsFor(everyone);
    expect(splitSections(student, 'tablet').more).toEqual([]);
    expect(splitSections(student, 'mobile').more).toEqual([]);
  });

  it('own the pages under them', () => {
    const sections = sectionsFor({ teacher: true, admin: true, root: true });
    const at = (pathname: string) => activeSection(sections, pathname);
    expect(at('/')).toBe('hub');
    expect(at('/courses/c1')).toBe('hub');
    expect(at('/lessons/l1/test')).toBe('hub');
    expect(at('/topics/t1/check')).toBe('hub');
    expect(at('/history/a1')).toBe('history');
    expect(at('/studio/courses/c1/lessons/l1')).toBe('studio');
    expect(at('/teaching/inbox')).toBe('students');
    expect(at('/help/getting-started')).toBe('help');
    // A name that only begins like a section is not that section.
    expect(at('/helpful')).toBe('');
    // Pages of the account, and pages outside the application's sections.
    expect(at('/settings')).toBe('');
    expect(at('/login')).toBe('');
  });
});
