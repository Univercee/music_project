import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { SearchField } from './SearchField';

const meta = {
  title: 'Components/SearchField',
  component: SearchField,
  args: { label: 'Поиск по гаммам', placeholder: 'Поиск гаммы или лада', onChange: fn() },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 420 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof SearchField>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};

export const Filled: Story = { args: { defaultValue: 'G-dur соль мажор' } };

/** With `onVoice` the microphone appears. */
export const WithVoiceInput: Story = { args: { onVoice: fn(), voiceLabel: 'Голосовой ввод' } };

export const Disabled: Story = { args: { disabled: true, onVoice: fn(), voiceLabel: 'Голосовой ввод' } };
