import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';

import { Checkbox, Radio } from './Checkbox';

const meta = {
  title: 'Components/Checkbox',
  component: Checkbox,
  args: { label: 'Анна Каренина' },
} satisfies Meta<typeof Checkbox>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const Checked: Story = { args: { defaultChecked: true } };

export const WithHint: Story = {
  args: { label: 'В архив', hint: 'Снять с показа для всех, кроме вас. Прогресс учеников сохраняется.' },
};

export const Disabled: Story = { args: { disabled: true, defaultChecked: true } };

/** Any number of a set: each line is pressed as a whole. */
export const Several: Story = {
  render: () => (
    <div style={{ display: 'grid', gap: 8 }}>
      <Checkbox label="Анна Каренина" defaultChecked />
      <Checkbox label="Борис Годунов" />
      <Checkbox label="Вера Засулич" />
    </div>
  ),
};

function Visibility() {
  const [value, setValue] = useState('private');
  return (
    <div role="radiogroup" aria-label="Видимость" style={{ display: 'grid', gap: 8 }}>
      <Radio
        name="visibility"
        label="Приватный"
        hint="Только вы и ученики, которым вы дали доступ."
        checked={value === 'private'}
        onChange={() => setValue('private')}
      />
      <Radio
        name="visibility"
        label="Общедоступный"
        hint="Показан в хабе и открыт всем."
        checked={value === 'public'}
        onChange={() => setValue('public')}
      />
    </div>
  );
}

/** `Radio`: one of several that exclude each other. */
export const RadioGroup: Story = { render: () => <Visibility /> };
