import { describe, expect, it } from 'vitest';

import type { RoleName as Role } from '@/shared/lib/roles';

import { activeSection, sectionsFor, splitSections } from './navigation';

const ids = (role: Role | undefined) => sectionsFor(role).map((section) => section.id);

describe('the sections of the application', () => {
  it('are those of the role\'s interface, in its order', () => {
    expect(ids('student')).toEqual(['hub', 'history', 'glossary', 'help']);
    expect(ids('teacher')).toEqual(['studio', 'students', 'hub', 'history', 'glossary', 'help']);
    expect(ids('admin')).toEqual(['moderation', 'feedback', 'hub', 'glossary', 'help']);
    expect(ids('developer')).toEqual(['tools']);
    expect(ids('root')).toEqual(['access', 'moderation', 'feedback', 'hub', 'help', 'seo', 'tools']);
    // Without an account: what is public, and what explains it.
    expect(ids(undefined)).toEqual(['hub', 'glossary', 'help']);
  });

  it('each lead somewhere, under a name and an icon', () => {
    for (const role of ['student', 'teacher', 'admin', 'root'] as const) {
      for (const section of sectionsFor(role)) {
        expect(section.path, section.id).toMatch(/^\//);
        expect(section.label, section.id).toBe(`nav.${section.id === 'students' ? 'students' : section.id}`);
        expect(section.icon, section.id).toBeTruthy();
      }
    }
  });

  it('are split between what a device shows and what is left, with nothing in both', () => {
    const split = (device: 'desktop' | 'tablet' | 'mobile') => {
      const { shown, more } = splitSections(sectionsFor('teacher'), device);
      return [shown.map((section) => section.id), more.map((section) => section.id)];
    };
    expect(split('desktop')).toEqual([['studio', 'students', 'hub', 'history', 'glossary', 'help'], []]);
    expect(split('tablet')).toEqual([['studio', 'students', 'hub', 'history'], ['glossary', 'help']]);
    expect(split('mobile')).toEqual([['studio', 'students', 'hub', 'history', 'glossary'], ['help']]);
  });

  it('leave nothing over when a device has room for them all', () => {
    for (const role of ['student', 'admin', 'developer'] as const) {
      expect(splitSections(sectionsFor(role), 'mobile').more, role).toEqual([]);
    }
    // Root has seven: on a phone the last two, SEO and the tools, are in the "more" menu.
    expect(splitSections(sectionsFor('root'), 'mobile').more.map((section) => section.id)).toEqual(['seo', 'tools']);
    // In the bar of a tablet. (Those of admin and root are down the side there, where all fit.)
    for (const role of ['student', 'developer'] as const) {
      expect(splitSections(sectionsFor(role), 'tablet').more, role).toEqual([]);
    }
  });

  it('own the pages under them', () => {
    const at = (role: Role, pathname: string) => activeSection(sectionsFor(role), pathname);
    expect(at('student', '/')).toBe('hub');
    // A course and what is in it are at their author's address: part of the hub.
    expect(at('student', '/anna/solfeggio')).toBe('hub');
    expect(at('student', '/anna/solfeggio/intervals/test')).toBe('hub');
    expect(at('student', '/anna/solfeggio/topics/basics/check')).toBe('hub');
    expect(at('teacher', '/anna/-/triads')).toBe('hub');
    expect(at('admin', '/anna/solfeggio')).toBe('hub');
    expect(at('student', '/history/a1')).toBe('history');
    expect(at('teacher', '/studio/anna/solfeggio/lessons/intervals')).toBe('studio');
    expect(at('teacher', '/teaching/inbox')).toBe('students');
    expect(at('admin', '/moderation')).toBe('moderation');
    expect(at('root', '/access')).toBe('access');
    expect(at('student', '/help/getting-started')).toBe('help');
    // A name that only begins like a section is not that section.
    expect(at('student', '/helpful')).toBe('');
    // Pages of the account, and pages outside the role's interface.
    expect(at('student', '/settings')).toBe('');
    expect(at('student', '/studio')).toBe('');
    expect(at('student', '/login')).toBe('');
  });
});
