import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';
import { fn } from 'storybook/test';

import { Select, type SelectProps } from './Select';

function Stateful({ value: initial, onChange, ...rest }: SelectProps<string>) {
  const [value, setValue] = useState(initial);
  return (
    <Select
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
  title: 'Components/Select',
  component: Select<string>,
  args: {
    label: 'Язык',
    value: 'ru',
    onChange: fn(),
    options: [
      { value: 'en', label: 'English', lang: 'en' },
      { value: 'ru', label: 'Русский', lang: 'ru' },
      { value: 'zh', label: '中文', lang: 'zh' },
    ],
  },
  argTypes: {
    size: { control: 'inline-radio', options: ['sm', 'md'] },
    align: { control: 'inline-radio', options: ['start', 'end'] },
  },
  render: (args) => <Stateful key={args.value} {...args} />,
  decorators: [
    (Story) => (
      <div style={{ minHeight: 220 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof Select<string>>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Click it, or focus it and press an arrow: the list is the kit's own. */
export const Default: Story = {};

/** For bars and menus: 36 px on every device, with an icon before the value. */
export const SmallWithIcon: Story = { args: { size: 'sm', icon: 'globe' } };

export const FullWidth: Story = {
  args: { fullWidth: true },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 320 }}>
        <Story />
      </div>
    ),
  ],
};

/** A long list scrolls inside itself, with the kit's scrollbar. */
export const ManyOptions: Story = {
  args: {
    label: 'Темп',
    value: '90',
    options: Array.from({ length: 16 }, (_, index) => ({ value: String(60 + index * 10), label: `${60 + index * 10} BPM` })),
  },
};

export const Disabled: Story = { args: { disabled: true } };

/** In a bar with little room (a phone's): the chosen option's short name, the list as usual. */
export const Compact: Story = {
  args: {
    size: 'sm',
    icon: 'globe',
    compact: true,
    value: 'ru',
    options: [
      { value: 'en', label: 'English', short: 'EN', lang: 'en' },
      { value: 'ru', label: 'Русский', short: 'RU', lang: 'ru' },
      { value: 'zh', label: '中文', short: '中文', lang: 'zh' },
    ],
  },
};
