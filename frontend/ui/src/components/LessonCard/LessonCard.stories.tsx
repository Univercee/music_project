import type { Meta, StoryObj } from '@storybook/react-vite';
import { fn } from 'storybook/test';

import { LessonCard } from './LessonCard';

const meta = {
  title: 'Components/LessonCard',
  component: LessonCard,
  args: {
    tag: 'Урок 14',
    duration: '12 мин',
    title: 'Квинтовый круг и разрешение неустойчивых ступеней',
    description: 'Интонационная работа над вводными тонами VII и II в мажорных трезвучиях.',
    progress: 82,
    progressLabel: 'Прогресс ступени',
    actionLabel: 'Продолжить',
    onAction: fn(),
  },
  argTypes: { progress: { control: { type: 'range', min: 0, max: 100, step: 1 } } },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof LessonCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const InProgress: Story = {};

/** A lesson not begun has no progress bar at all. */
export const NotStarted: Story = { args: { tag: 'Урок 1', title: 'Нотный стан', description: undefined, progress: undefined, actionLabel: 'Начать' } };
