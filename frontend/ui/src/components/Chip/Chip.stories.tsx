import type { Meta, StoryObj } from '@storybook/react-vite';

import { ICON_NAMES } from '../Icon';

import { Chip } from './Chip';

const meta = {
  title: 'Components/Chip',
  component: Chip,
  args: { children: 'Освоено 100%', tone: 'success', icon: 'check-circle' },
  argTypes: {
    tone: { control: 'inline-radio', options: ['success', 'focus', 'locked', 'accent', 'neutral'] },
    icon: { control: 'select', options: [undefined, ...ICON_NAMES] },
  },
} satisfies Meta<typeof Chip>;

export default meta;
type Story = StoryObj<typeof meta>;

/** The text carries the meaning; the colour only supports it. */
export const Success: Story = {};
export const Focus: Story = { args: { tone: 'focus', icon: 'focus', children: 'Текущий фокус' } };
export const Locked: Story = { args: { tone: 'locked', icon: 'lock', children: 'Заблокировано' } };
export const Accent: Story = { args: { tone: 'accent', icon: undefined, children: '528 Hz Sol' } };
export const Neutral: Story = { args: { tone: 'neutral', icon: undefined, children: 'Дорийский лад' } };
