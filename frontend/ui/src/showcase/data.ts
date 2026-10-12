import type { TabItem } from '../components/BottomTabBar';
import type { SegmentOption } from '../components/SegmentedControl';
import type { SideNavItem } from '../components/SideNav';
import type { TopBarLink } from '../components/TopBar';

/** Sample content shared by the sections of the showcase. */
export type Mode = 'melody' | 'harmony' | 'dictation';

export const MODES: SegmentOption<Mode>[] = [
  { value: 'melody', label: 'Мелодия' },
  { value: 'harmony', label: 'Гармония' },
  { value: 'dictation', label: 'Диктант' },
];

export const DEGREES: [string, string][] = [
  ['I', 'Do'],
  ['II', 'Re'],
  ['III', 'Mi'],
  ['IV', 'Fa'],
  ['V', 'Sol'],
  ['VI', 'La'],
  ['VII', 'Si'],
];

export const LINKS: TopBarLink[] = [
  { id: 'overview', label: 'Обзор' },
  { id: 'scales', label: 'Гаммы' },
  { id: 'dictation', label: 'Диктант' },
  { id: 'player', label: 'Плеер' },
  { id: 'intervals', label: 'Интервалы' },
  { id: 'elements', label: 'Элементы' },
];

export const TABS: TabItem[] = [
  { id: 'overview', label: 'Обзор', icon: 'overview' },
  { id: 'scales', label: 'Гаммы', icon: 'scales' },
  { id: 'player', label: 'Плеер', icon: 'player' },
  { id: 'elements', label: 'Элементы', icon: 'elements' },
  { id: 'style', label: 'Стиль', icon: 'palette' },
];

export const SIDE_ITEMS: SideNavItem[] = [
  { id: 'overview', label: 'Учётные записи', icon: 'lock' },
  { id: 'scales', label: 'Модерация', icon: 'verified' },
  { id: 'player', label: 'Хаб', icon: 'overview' },
  { id: 'elements', label: 'Справка', icon: 'help' },
];

export const PEOPLE: { name: string; email: string; role: string; lessons: number; note?: string }[] = [
  { name: 'Анна Каренина', email: 'anna@example.com', role: 'Ученик', lessons: 14 },
  { name: 'Борис Годунов', email: 'boris@example.com', role: 'Учитель', lessons: 32, note: 'Заблокирован: спам в названиях уроков.' },
  { name: 'Вера Засулич', email: 'vera@example.com', role: 'Администратор', lessons: 0 },
];
