import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { Chip } from '../Chip';

import { TopBar } from './TopBar';

const meta = {
  title: 'Components/TopBar',
  component: TopBar,
  parameters: { layout: 'fullscreen' },
  args: {
    brand: 'Harmonic Solfeggio',
    activeId: 'overview',
    navLabel: 'Основная',
    badge: <Chip tone="success">v3.0 Laurel</Chip>,
    pitch: 'A4 = 440 Hz',
    menuLabel: 'Настройки',
    accountLabel: 'Профиль',
    onNavigate: fn(),
    onMenu: fn(),
    onAccount: fn(),
    links: [
      { id: 'overview', label: 'Обзор' },
      { id: 'scales', label: 'Гаммы' },
      { id: 'dictation', label: 'Диктант' },
      { id: 'player', label: 'Плеер' },
      { id: 'intervals', label: 'Интервалы' },
      { id: 'elements', label: 'Элементы' },
    ],
  },
} satisfies Meta<typeof TopBar>;

export default meta;
type Story = StoryObj<typeof meta>;

/**
 * Desktop shows the whole navigation and the reference pitch, a tablet the first
 * four sections, a phone the title of the current one. Switch the device in the toolbar.
 */
export const Default: Story = {};

export const Tablet: Story = { globals: { device: 'tablet' } };

export const Mobile: Story = { globals: { device: 'mobile' } };

/** No links of its own: the sections are in a SideNav beside the page, and the bar names the current one. */
export const WithoutLinks: Story = { args: { links: [], activeId: '', title: 'Модерация', pitch: undefined } };

/** The application's own controls go before the avatar. */
export const WithActions: Story = { args: { pitch: undefined, actions: <Chip tone="neutral">RU</Chip> } };

/** A visitor who is not signed in: no sections, no account, only what the application puts in the bar. */
export const Visitor: Story = { args: { links: [], activeId: '', badge: undefined, pitch: undefined, onMenu: undefined, account: false, actions: <Chip tone="neutral">RU</Chip> } };

/** The logo leads to the product's front page. */
export const BrandLink: Story = { args: { brandHref: '#front-page', brandLabel: 'Harmonic Solfeggio, the front page' } };

/** A phone, a visitor, a long section title: the title gives way to the actions, it does not run under them. */
export const MobileVisitorLongTitle: Story = {
  globals: { device: 'mobile' },
  args: { links: [], activeId: '', title: 'Справочник терминов и обозначений', badge: undefined, pitch: undefined, onMenu: undefined, account: false, actions: <Chip tone="neutral">Войти · RU</Chip> },
};

/** No badge, no pitch, no settings: only what is always there. */
export const Minimal: Story = { args: { badge: undefined, pitch: undefined, onMenu: undefined } };
