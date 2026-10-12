import { describe, expect, it } from 'vitest';

import { homeFor, INTERFACES, LEARNERS, MODERATORS, ROLES } from './roles';

describe('the interface of each role', () => {
  it('is defined for every role, and starts with the page the role lands on', () => {
    expect(Object.keys(INTERFACES).sort()).toEqual([...ROLES].sort());
    expect(homeFor('student')).toBe('/');
    expect(homeFor('teacher')).toBe('/studio');
    expect(homeFor('admin')).toBe('/moderation');
    expect(homeFor('root')).toBe('/access');
    expect(homeFor(undefined)).toBe('/');
  });

  it('gives each role its own work and nobody else\'s', () => {
    expect(INTERFACES.student.sections).toEqual(['hub', 'history', 'glossary', 'help']);
    expect(INTERFACES.teacher.sections).toEqual(['studio', 'students', 'hub', 'history', 'glossary', 'help']);
    expect(INTERFACES.admin.sections).toEqual(['moderation', 'hub', 'glossary', 'help']);
    expect(INTERFACES.root.sections).toEqual(['access', 'moderation', 'hub', 'help']);
    // No role includes another: an admin has no studio, a teacher does not moderate.
    expect(INTERFACES['admin'].sections.includes('studio')).toBe(false);
    expect(INTERFACES['root'].sections.includes('studio')).toBe(false);
    expect(INTERFACES['teacher'].sections.includes('moderation')).toBe(false);
    expect(INTERFACES['admin'].sections.includes('access')).toBe(false);
  });

  it('lets everyone see what is published, so that it can be learned or reported', () => {
    for (const role of ROLES) expect(INTERFACES[role].sections.includes('hub'), role).toBe(true);
  });

  it('knows who learns and who moderates', () => {
    expect(LEARNERS).toEqual(['student', 'teacher']);
    expect(MODERATORS).toEqual(['admin', 'root']);
    for (const role of ROLES) expect(INTERFACES[role].sections.includes('history'), role).toBe(LEARNERS.includes(role));
    for (const role of ROLES) expect(INTERFACES[role].sections.includes('moderation'), role).toBe(MODERATORS.includes(role));
  });
});
