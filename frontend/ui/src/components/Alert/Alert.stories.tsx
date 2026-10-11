import type { Meta, StoryObj } from '@storybook/react-vite';

import { Alert } from './Alert';

const meta = {
  title: 'Components/Alert',
  component: Alert,
  args: { tone: 'info', title: 'Проверьте почту', children: 'Мы отправили письмо со ссылкой для подтверждения.' },
  argTypes: { tone: { control: 'inline-radio', options: ['info', 'success', 'danger', 'warning'] } },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 480 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof Alert>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Info: Story = {};
export const Success: Story = { args: { tone: 'success', title: 'Урок пройден', children: 'Лучший результат: 100%.' } };
export const Danger: Story = { args: { tone: 'danger', title: undefined, children: 'Не удалось загрузить данные. Попробуйте ещё раз.' } };
export const Warning: Story = { args: { tone: 'warning', title: 'Нет соединения', children: 'Ответы будут отправлены, когда сеть вернётся.' } };

/** `live`: read out by a screen reader the moment it appears. */
export const Live: Story = { args: { live: true, title: undefined, children: 'Сохранено.' } };
