import type { Meta, StoryObj } from '@storybook/react-vite';

import { Meter, Progress } from './Progress';

const meta = {
  title: 'Components/Progress',
  component: Progress,
  args: { label: 'Загрузка урока', value: 35, tone: 'olive' },
  argTypes: {
    value: { control: { type: 'range', min: 0, max: 100, step: 1 } },
    tone: { control: 'inline-radio', options: ['olive', 'lavender', 'soft'] },
  },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 420 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof Progress>;

export default meta;
type Story = StoryObj<typeof meta>;

/** One bar. Its value is kept between 0 and 100. */
export const Bar: Story = {};

export const Lavender: Story = { args: { tone: 'lavender', value: 88 } };

/** `Meter`: the bar with its name and its number, so that colour is never the only carrier. */
export const WithLabelAndNumber: Story = {
  render: (args) => <Meter label={args.label} value={args.value} tone={args.tone} />,
  args: { label: 'Интервалы вверх', value: 94 },
};

export const Meters: Story = {
  render: () => (
    <div style={{ display: 'grid', gap: 16 }}>
      <Meter label="Интервалы вверх" value={94} />
      <Meter label="Трезвучия в ладу" value={88} tone="lavender" />
      <Meter label="Септаккорды на слух" value={76} tone="soft" />
    </div>
  ),
};
