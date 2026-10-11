import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { Tuner } from './Tuner';

const meta = {
  title: 'Components/Tuner',
  component: Tuner,
  args: {
    title: 'Интонационный тюнер',
    note: 'G4 Sol • 392.2 Hz',
    cents: 1.8,
    deviationLabel: 'Отклонение:',
    status: 'Чистый унисон',
    references: ['432 Hz', '440 Hz', '444 Hz'],
    activeReference: '440 Hz',
    referencesLabel: 'Эталон строя',
    calibration: 'Калибровка активна',
    onReferenceChange: fn(),
  },
  // Move the slider in the controls: the needle and the number follow.
  argTypes: { cents: { control: { type: 'range', min: -60, max: 60, step: 0.1 } } },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 680 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof Tuner>;

export default meta;
type Story = StoryObj<typeof meta>;

export const InTune: Story = {};

export const Sharp: Story = { args: { cents: 23.4, status: 'Завышено' } };

export const Flat: Story = { args: { cents: -31, status: 'Занижено' } };

/** Past the end of the scale the needle stays on it; the number is still the true one. */
export const OffTheScale: Story = { args: { cents: -72.25, status: 'Занижено' } };

/** No reference pitches and no calibration line: the card has no footer. */
export const WithoutFooter: Story = { args: { references: undefined, activeReference: undefined, calibration: undefined, status: undefined } };
