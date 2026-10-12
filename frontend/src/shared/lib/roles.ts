/**
 * The interface each role gets. An account has exactly one role, and a role is a
 * job of its own: a student learns and has teachers, a teacher writes courses and
 * has students, an admin moderates, root manages the accounts. No role includes
 * another: a teacher is nobody's student, an admin does not get the teacher's
 * studio. The role is chosen at registration and is not the account's to change.
 *
 * This only decides what the application shows; the server checks every request.
 */
export const ROLES = ['student', 'teacher', 'admin', 'root'] as const;
export type RoleName = (typeof ROLES)[number];

/** A section of the application: an entry of the navigation and the pages under it. */
export type SectionId = 'hub' | 'history' | 'studio' | 'students' | 'moderation' | 'access' | 'glossary' | 'help';

interface RoleInterface {
  /** Where the account lands after signing in, and where a page that is not its own sends it. */
  home: string;
  /** Its sections, most used first. */
  sections: readonly SectionId[];
}

export const INTERFACES: Record<RoleName, RoleInterface> = {
  student: { home: '/', sections: ['hub', 'history', 'glossary', 'help'] },
  teacher: { home: '/studio', sections: ['studio', 'students', 'hub', 'history', 'glossary', 'help'] },
  admin: { home: '/moderation', sections: ['moderation', 'hub', 'glossary', 'help'] },
  root: { home: '/access', sections: ['access', 'moderation', 'hub', 'help'] },
};

export const homeFor = (role: RoleName | undefined): string => (role ? INTERFACES[role].home : '/');

/** Whether the role's interface has this section. */
export const hasSection = (role: RoleName | undefined, section: SectionId): boolean =>
  role !== undefined && INTERFACES[role].sections.includes(section);

/** Those who take lessons and tests, their own or of others: they keep a history of results. */
export const LEARNERS: readonly RoleName[] = ['student', 'teacher'];
/** Those who have teachers: they accept invitations and send results. */
export const STUDENTS: readonly RoleName[] = ['student'];
/** Those who hand users and content over for moderation. */
export const MODERATORS: readonly RoleName[] = ['admin', 'root'];
