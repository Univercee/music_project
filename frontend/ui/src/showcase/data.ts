import type { TabItem } from '../components/BottomTabBar';
import type { SegmentOption } from '../components/SegmentedControl';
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
