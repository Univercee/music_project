import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { ICON_NAMES } from '../Icon';

import { Button, buttonClassName } from './Button';

const meta = {
  title: 'Components/Button',
  component: Button,
  args: { children: 'Начать диктант', variant: 'primary', icon: 'play-circle', onClick: fn() },
  argTypes: {
    variant: { control: 'inline-radio', options: ['primary', 'secondary', 'ghost', 'text'] },
    size: { control: 'inline-radio', options: ['sm', 'md'] },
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

/** No surface of its own: for an action inside a line or a dense list. */
export const Text: Story = { args: { variant: 'text', icon: undefined, children: 'Отправить ещё раз' } };

/** For toolbars and rows of a table: the same on every device. */
export const Small: Story = { args: { size: 'sm', variant: 'ghost', icon: undefined, children: 'Изменить' } };

/** A toggle that is on: announced with aria-pressed. */
export const Pressed: Story = { args: { variant: 'secondary', icon: 'mic', pressed: true, children: 'Слушаю тон…' } };

export const Disabled: Story = { args: { disabled: true, children: 'Недоступно' } };

export const WithoutIcon: Story = { args: { icon: undefined, children: 'Без иконки' } };

export const FullWidth: Story = { args: { fullWidth: true } };

/** A link with the classes of a button (`buttonClassName`): the two cannot be told apart. */
export const LinkAsButton: Story = {
  render: (args) => (
    <div style={{ display: 'flex', gap: 12 }}>
      <Button {...args}>Новый курс</Button>
      <a href="#new-lesson" className={buttonClassName({ variant: args.variant, size: args.size })}>
        Новый урок
      </a>
    </div>
  ),
  args: { icon: undefined },
};
