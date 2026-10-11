import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { ICON_NAMES } from '../Icon';

import { Button } from './Button';

const meta = {
  title: 'Components/Button',
  component: Button,
  args: { children: 'Начать диктант', variant: 'primary', icon: 'play-circle', onClick: fn() },
  argTypes: {
    variant: { control: 'inline-radio', options: ['primary', 'secondary', 'ghost'] },
    icon: { control: 'select', options: [undefined, ...ICON_NAMES] },
  },
} satisfies Meta<typeof Button>;

export default meta;
type Story = StoryObj<typeof meta>;

/** One main action on a screen. */
export const Primary: Story = {};

/** Singing and sound. */
export const Secondary: Story = { args: { variant: 'secondary', icon: 'mic', children: 'Спеть в ладу' } };

/** Everything else. */
export const Ghost: Story = { args: { variant: 'ghost', icon: 'score', children: 'Партитура нот' } };

/** A toggle that is on: announced with aria-pressed. */
export const Pressed: Story = { args: { variant: 'secondary', icon: 'mic', pressed: true, children: 'Слушаю тон…' } };

export const Disabled: Story = { args: { disabled: true, children: 'Недоступно' } };

export const WithoutIcon: Story = { args: { icon: undefined, children: 'Без иконки' } };

export const FullWidth: Story = { args: { fullWidth: true } };
