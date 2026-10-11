import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { ICON_NAMES } from '../Icon';

import { IconButton, type IconButtonVariant } from './IconButton';

const VARIANTS: IconButtonVariant[] = ['primary', 'secondary', 'tonal', 'neutral', 'ghost'];

const meta = {
  title: 'Components/IconButton',
  component: IconButton,
  args: { icon: 'play', label: 'Воспроизвести', variant: 'primary', onClick: fn() },
  argTypes: {
    variant: { control: 'inline-radio', options: VARIANTS },
    icon: { control: 'select', options: ICON_NAMES },
  },
} satisfies Meta<typeof IconButton>;

export default meta;
type Story = StoryObj<typeof meta>;

/** `label` is required: it is the only name the button has. */
export const Default: Story = {};

export const Variants: Story = {
  render: (args) => (
    <div style={{ display: 'flex', gap: 12 }}>
      {VARIANTS.map((variant) => (
        <IconButton key={variant} {...args} variant={variant} label={variant} />
      ))}
    </div>
  ),
};

export const Pressed: Story = { args: { icon: 'repeat', label: 'Повтор включён', variant: 'neutral', pressed: true } };

export const Disabled: Story = { args: { icon: 'mic-off', label: 'Микрофон выключен', variant: 'neutral', disabled: true } };
