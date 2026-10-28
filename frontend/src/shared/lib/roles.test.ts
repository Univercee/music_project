import { describe, expect, it } from 'vitest';

import { DEVELOPERS, homeUrl, INTERFACES, LEARNERS, MODERATORS, ROLES, SECTION_PERMISSIONS } from './roles';

describe('the interface of each role', () => {
  it('is defined for every role, and starts with the page the role lands on', () => {
    expect(Object.keys(INTERFACES).sort()).toEqual([...ROLES].sort());
    expect(homeUrl('student')).toBe('/');
    expect(homeUrl('teacher')).toBe('/studio');
    expect(homeUrl('admin')).toBe('/moderation');
    expect(homeUrl('developer')).toBe('/portal');
    expect(homeUrl('root')).toBe('/access');
    expect(homeUrl(undefined)).toBe('/');
  });

  it('gives each role its own work and nobody else\'s', () => {
    expect(INTERFACES.student.sections).toEqual(['hub', 'history', 'glossary', 'help']);
    expect(INTERFACES.teacher.sections).toEqual(['studio', 'students', 'hub', 'history', 'glossary', 'help']);
    expect(INTERFACES.admin.sections).toEqual(['moderation', 'feedback', 'hub', 'glossary', 'help', 'seo', 'access']);
    expect(INTERFACES.developer.sections).toEqual(['tools', 'access']);
    // Root goes everywhere, the tools of the developers included.
    expect(INTERFACES.root.sections).toEqual(['access', 'moderation', 'feedback', 'hub', 'help', 'seo', 'tools']);
    // No role includes another: an admin has no studio, a teacher does not moderate.
    expect(INTERFACES['admin'].sections.includes('studio')).toBe(false);
    expect(INTERFACES['root'].sections.includes('studio')).toBe(false);
    expect(INTERFACES['teacher'].sections.includes('moderation')).toBe(false);
    // The accounts are an admin's or a developer's only with the permission (SECTION_PERMISSIONS).
  expect(SECTION_PERMISSIONS.access).toBe('accounts.manage');
    // So is the page "SEO".
    expect(SECTION_PERMISSIONS.seo).toBe('seo.manage');
  });

  it('lets everyone who has a part in the product see what is published', () => {
    // To learn it or to report it. A developer has no part in the product.
    for (const role of ROLES) {
      expect(INTERFACES[role].sections.includes('hub'), role).toBe(role !== 'developer');
    }
  });

  it('lets developers and root into the tools, and nobody else', () => {
    expect(DEVELOPERS).toEqual(['developer', 'root']);
    for (const role of ROLES) expect(INTERFACES[role].sections.includes('tools'), role).toBe(DEVELOPERS.includes(role));
  });

  it('knows who learns and who moderates', () => {
    expect(LEARNERS).toEqual(['student', 'teacher']);
    expect(MODERATORS).toEqual(['admin', 'root']);
    for (const role of ROLES) expect(INTERFACES[role].sections.includes('history'), role).toBe(LEARNERS.includes(role));
    for (const role of ROLES) expect(INTERFACES[role].sections.includes('moderation'), role).toBe(MODERATORS.includes(role));
  });
});
