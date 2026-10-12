import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { TextArea } from './TextArea';

const meta = {
  title: 'Components/TextArea',
  component: TextArea,
  args: { label: 'Причина', placeholder: 'Что нужно проверить', onChange: fn() },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 420 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof TextArea>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};
export const Filled: Story = { args: { defaultValue: 'Глава 2 повторяет чужой учебник слово в слово.' } };

/** The hint is tied to the field: a screen reader reads it after the label. */
export const WithHint: Story = { args: { label: 'Заметка для автора', hint: 'Автор увидит её в студии.', rows: 2 } };
export const Disabled: Story = { args: { disabled: true, defaultValue: 'Отправлено.' } };
