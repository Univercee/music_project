import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { Button } from '../Button';

import { Footer } from './Footer';

const meta = {
  title: 'Components/Footer',
  component: Footer,
  args: {
    brand: 'EasyMusic',
    brandHref: '#front-page',
    brandLabel: 'EasyMusic — главная страница',
    navLabel: 'Подвал',
    onNavigate: fn(),
    links: [
      { id: 'home', label: 'Главная страница', href: '#home' },
      { id: 'help', label: 'Справка', href: '#help' },
      { id: 'glossary', label: 'Справочник', href: '#glossary' },
    ],
    note: '© 2026 EasyMusic',
  },
} satisfies Meta<typeof Footer>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** With a control of the application's own: a way to report a problem. */
export const WithAction: Story = {
  args: {
    actions: (
      <Button variant="secondary" size="sm" icon="help">
        Сообщить об ошибке
      </Button>
    ),
  },
};

/** On a phone the row wraps: nothing runs off the screen. */
export const Mobile: Story = {
  globals: { device: 'mobile' },
  args: WithAction.args,
};

/** Only whose the product is. */
export const Minimal: Story = { args: { links: [], brandHref: undefined, note: undefined } };
