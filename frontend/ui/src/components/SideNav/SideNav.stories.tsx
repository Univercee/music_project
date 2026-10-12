import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { Chip } from '../Chip';

import { SideNav } from './SideNav';

const meta = {
  title: 'Components/SideNav',
  component: SideNav,
  args: {
    label: 'Разделы',
    activeId: 'cases',
    onSelect: fn(),
    items: [
      { id: 'accounts', label: 'Учётные записи', icon: 'lock' },
      { id: 'cases', label: 'Модерация', icon: 'verified' },
      { id: 'hub', label: 'Хаб', icon: 'overview' },
      { id: 'help', label: 'Справка', icon: 'help' },
    ],
  },
  decorators: [
    (Story) => (
      <div style={{ width: 256, height: 420 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof SideNav>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** With a line saying whose panel it is, a count of what waits, and a footer. */
export const WithHeadingAndBadge: Story = {
  args: {
    heading: 'Администратор',
    footer: 'ProjectMusic 0.11',
    items: [
      { id: 'accounts', label: 'Учётные записи', icon: 'lock' },
      { id: 'cases', label: 'Модерация', icon: 'verified', badge: <Chip tone="warning">3</Chip> },
      { id: 'hub', label: 'Хаб', icon: 'overview' },
      { id: 'help', label: 'Справка', icon: 'help' },
    ],
  },
};

/** A name that does not fit is cut, not wrapped: the panel keeps its rhythm. */
export const LongLabels: Story = {
  args: {
    activeId: 'accounts',
    items: [
      { id: 'accounts', label: 'Учётные записи и права администраторов', icon: 'lock' },
      { id: 'cases', label: 'Модерация', icon: 'verified' },
    ],
  },
};
