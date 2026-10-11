import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { TextField } from './TextField';

const meta = {
  title: 'Components/TextField',
  component: TextField,
  args: { label: 'Электронная почта', type: 'email', placeholder: 'name@example.com', onChange: fn() },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof TextField>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};
export const Filled: Story = { args: { defaultValue: 'anna@example.com' } };

/** The hint is tied to the field: a screen reader reads it after the label. */
export const WithHint: Story = { args: { label: 'Пароль', type: 'password', placeholder: undefined, hint: 'Не короче 10 знаков.' } };
export const Disabled: Story = { args: { disabled: true, defaultValue: 'anna@example.com' } };
