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

/** A password: the button at the end shows what was typed, and hides it again. */
export const Password: Story = {
  args: {
    label: 'Пароль',
    type: 'password',
    placeholder: undefined,
    defaultValue: 'correct horse battery staple',
    showPasswordLabel: 'Показать пароль',
    hidePasswordLabel: 'Скрыть пароль',
  },
};

/** What is typed is wrong: the border, and the hint that says why. */
export const Invalid: Story = { args: { invalid: true, defaultValue: 'anna@', hint: 'Это не адрес электронной почты.' } };

/** A number, with the browser's own steps. */
export const Numeric: Story = { args: { label: 'Проходной балл, %', type: 'number', min: 0, max: 100, defaultValue: 70, placeholder: undefined } };

/** Named for assistive technology only, where the layout names it otherwise (a language's code beside it). */
export const HiddenLabel: Story = { args: { label: 'Название (RU)', hideLabel: true, type: 'text', placeholder: 'Название урока' } };
