import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { ICON_NAMES } from '../Icon';

import { ToolTile } from './ToolTile';

const meta = {
  title: 'Components/ToolTile',
  component: ToolTile,
  args: { icon: 'metronome', title: 'Метроном', value: '120 BPM', meta: '4/4', tone: 'lavender', onOpen: fn() },
  argTypes: {
    tone: { control: 'inline-radio', options: ['lavender', 'olive', 'neutral', 'solid'] },
    icon: { control: 'select', options: ICON_NAMES },
  },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 280 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof ToolTile>;

export default meta;
type Story = StoryObj<typeof meta>;

/** With `onOpen` the whole tile is a button. */
export const Lavender: Story = {};
export const Olive: Story = { args: { icon: 'tuning-fork', title: 'Камертон', value: '440.00 Hz', meta: 'A4', tone: 'olive' } };
export const Neutral: Story = { args: { icon: 'shuffle', title: 'Генератор', value: 'Ч.4 • М.6', meta: 'Случайный', tone: 'neutral' } };
export const Solid: Story = { args: { icon: 'dictation', title: 'Диктант', value: '8 тактов', meta: 'Экзамен', tone: 'solid' } };

/** Without `onOpen` it is plain content. */
export const Static: Story = { args: { onOpen: undefined } };
