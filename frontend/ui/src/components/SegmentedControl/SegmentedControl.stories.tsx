import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';
import { fn } from 'storybook/test';

import { SegmentedControl, type SegmentedControlProps } from './SegmentedControl';

function Stateful({ value: initial, onChange, ...rest }: SegmentedControlProps<string>) {
  const [value, setValue] = useState(initial);
  return (
    <SegmentedControl
      {...rest}
      value={value}
      onChange={(next) => {
        setValue(next);
        onChange(next);
      }}
    />
  );
}

const meta = {
  title: 'Components/SegmentedControl',
  component: SegmentedControl<string>,
  args: {
    label: 'Режим упражнения',
    value: 'melody',
    onChange: fn(),
    options: [
      { value: 'melody', label: 'Мелодия' },
      { value: 'harmony', label: 'Гармония' },
      { value: 'dictation', label: 'Диктант' },
    ],
  },
  render: (args) => <Stateful key={args.value} {...args} />,
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 420 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof SegmentedControl<string>>;

export default meta;
type Story = StoryObj<typeof meta>;

/** A radio group: Tab reaches it once, the arrows move the choice. */
export const Default: Story = {};

export const TwoOptions: Story = {
  args: {
    label: 'Лад',
    value: 'major',
    options: [
      { value: 'major', label: 'Мажор' },
      { value: 'minor', label: 'Минор' },
    ],
  },
};
