import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';
import { fn } from 'storybook/test';

import { Slider, type SliderProps } from './Slider';

function Stateful(props: SliderProps) {
  const [value, setValue] = useState(props.value);
  return (
    <Slider
      {...props}
      value={value}
      onChange={(next) => {
        setValue(next);
        props.onChange(next);
      }}
    />
  );
}

const meta = {
  title: 'Components/Slider',
  component: Slider,
  args: { label: 'Громкость', value: 60, min: 0, max: 100, step: 5, onChange: fn(), format: (value: number) => `${value} %` },
  render: (args) => <Stateful key={args.value} {...args} />,
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof Slider>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** A tempo: another scale, another step, the value as it is said. */
export const Tempo: Story = { args: { label: 'Темп', value: 72, min: 40, max: 160, step: 4, format: (value: number) => `${value} уд/мин` } };

/** Named by a heading above it: the name is for assistive technology only. */
export const HiddenLabel: Story = { args: { hideLabel: true } };

export const Disabled: Story = { args: { disabled: true } };
