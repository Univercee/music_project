import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { BottomTabBar } from './BottomTabBar';

const meta = {
  title: 'Components/BottomTabBar',
  component: BottomTabBar,
  // The phone's navigation: shown at the phone's sizes.
  globals: { device: 'mobile' },
  args: {
    label: 'Разделы',
    activeId: 'overview',
    onSelect: fn(),
    items: [
      { id: 'overview', label: 'Обзор', icon: 'overview' },
      { id: 'scales', label: 'Гаммы', icon: 'scales' },
      { id: 'player', label: 'Плеер', icon: 'player' },
      { id: 'elements', label: 'Элементы', icon: 'elements' },
      { id: 'style', label: 'Стиль', icon: 'palette' },
    ],
  },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 390 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof BottomTabBar>;

export default meta;
type Story = StoryObj<typeof meta>;

export const FiveSections: Story = {};

export const ThreeSections: Story = {
  args: {
    activeId: 'player',
    items: [
      { id: 'overview', label: 'Обзор', icon: 'overview' },
      { id: 'scales', label: 'Гаммы', icon: 'scales' },
      { id: 'player', label: 'Плеер', icon: 'player' },
    ],
  },
};
