import type { Role } from '@/shared/api/types';
import { INTERFACES, type SectionId } from '@/shared/lib/roles';
import type { Device, IconName } from '@/shared/ui/shell';

/** A section of the application, as the bars and the menu list it. */
export interface Section {
  id: SectionId;
  path: string;
  /** Key of its name in the `common` translations. */
  label: string;
  icon: IconName;
  /** Other paths that belong to it: a lesson is part of the hub. */
  also?: string[];
}

const SECTIONS: Record<SectionId, Omit<Section, 'id'>> = {
  hub: { path: '/', label: 'nav.hub', icon: 'overview', also: ['/courses', '/lessons', '/topics'] },
  history: { path: '/history', label: 'nav.history', icon: 'timer' },
  studio: { path: '/studio', label: 'nav.studio', icon: 'dictation' },
  students: { path: '/teaching', label: 'nav.students', icon: 'user' },
  moderation: { path: '/moderation', label: 'nav.moderation', icon: 'verified' },
  access: { path: '/access', label: 'nav.access', icon: 'lock' },
  glossary: { path: '/glossary', label: 'nav.glossary', icon: 'library' },
  help: { path: '/help', label: 'nav.help', icon: 'help' },
};

/**
 * The sections of a role's interface, most used first (shared/lib/roles.ts says
 * which). Settings are not one of them: they belong to the account, and are
 * reached from its menu.
 */
export function sectionsFor(role: Role | undefined): Section[] {
  if (!role) return [];
  return INTERFACES[role].sections.map((id) => ({ id, ...SECTIONS[id] }));
}

/**
 * How many sections each device shows by itself: a desktop's bar all of them, a
 * tablet's bar four (the kit's TopBar hides the rest), a phone's tab bar five.
 */
const SHOWN: Record<Device, number> = { desktop: Infinity, tablet: 4, mobile: 5 };

/** The sections a device shows, and those left for the "more" menu. Never the same one twice. */
export function splitSections(sections: readonly Section[], device: Device): { shown: Section[]; more: Section[] } {
  const count = SHOWN[device];
  return { shown: sections.slice(0, count), more: sections.slice(count) };
}

const within = (pathname: string, path: string) => pathname === path || pathname.startsWith(`${path}/`);

/** The section a page belongs to; none for the pages outside them (settings, signing in). */
export function activeSection(sections: readonly Section[], pathname: string): string {
  const match = sections.find((section) =>
    section.path === '/'
      ? pathname === '/' || (section.also ?? []).some((path) => within(pathname, path))
      : within(pathname, section.path),
  );
  return match?.id ?? '';
}
