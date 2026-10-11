import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { ResonatorCard } from './ResonatorCard';

const meta = {
  title: 'Components/ResonatorCard',
  component: ResonatorCard,
  args: {
    tag: 'Резонатор',
    title: 'Чистый тон Solfeggio 528 Hz',
    description: 'Частота трансформации и гармонизации слухового нерва в покое.',
    parameter: { label: 'Синусоида 1.0', value: '-12 dB' },
    actionLabel: 'Подать резонанс',
    onAction: fn(),
  },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof ResonatorCard>;

export default meta;
type Story = StoryObj<typeof meta>;

/** The dark accent card: no more than one on a screen. */
export const Default: Story = {};

export const WithoutParameter: Story = { args: { parameter: undefined } };
