import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';
import { fn } from 'storybook/test';

import { Toggle, type ToggleProps } from './Toggle';

/** The story keeps the state the application would: the control itself is controlled. */
function Stateful({ checked: initial, onChange, ...rest }: ToggleProps) {
  const [checked, setChecked] = useState(initial);
  return (
    <Toggle
      {...rest}
      checked={checked}
      onChange={(next) => {
        setChecked(next);
        onChange(next);
      }}
    />
  );
}

const meta = {
  title: 'Components/Toggle',
  component: Toggle,
  args: { label: 'Гармонический дубль', description: 'Добавлять терцию', checked: false, onChange: fn() },
  // Remounted when `checked` is changed in the controls, so that they stay in charge.
  render: (args) => <Stateful key={String(args.checked)} {...args} />,
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof Toggle>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Off: Story = {};
export const On: Story = { args: { label: 'Аудио-ориентир камертона', description: 'Непрерывный тон A4', checked: true } };
export const WithoutDescription: Story = { args: { description: undefined } };
export const Disabled: Story = { args: { label: 'Запись сессии', description: 'Недоступно без микрофона', disabled: true } };
