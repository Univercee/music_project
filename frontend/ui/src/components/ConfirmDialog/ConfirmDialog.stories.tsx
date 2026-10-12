import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';
import { fn } from 'storybook/test';

import { Button } from '../Button';

import { ConfirmDialog } from './ConfirmDialog';

const meta = {
  title: 'Components/ConfirmDialog',
  component: ConfirmDialog,
  parameters: { layout: 'fullscreen' },
  args: {
    open: true,
    title: 'Убрать Анну из учеников?',
    children: 'Она потеряет доступ ко всему, чем вы с ней поделились.',
    confirmLabel: 'Убрать',
    cancelLabel: 'Отмена',
    onConfirm: fn(),
    onCancel: fn(),
  },
} satisfies Meta<typeof ConfirmDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** What cannot be taken back says so by the colour of its button. */
export const Destructive: Story = {
  args: { destructive: true, title: 'Удалить статью на всех языках?', children: 'Это нельзя отменить.', confirmLabel: 'Удалить' },
};

export const TitleOnly: Story = { args: { children: undefined, title: 'Уйти без сохранения?', confirmLabel: 'Уйти' } };

function Asked() {
  const [open, setOpen] = useState(false);
  const [answer, setAnswer] = useState('ещё не спрашивали');
  const close = (said: string) => {
    setAnswer(said);
    setOpen(false);
  };
  return (
    <div style={{ padding: 24 }}>
      <Button onClick={() => setOpen(true)}>Убрать ученика</Button>
      <p>Ответ: {answer}</p>
      <ConfirmDialog
        open={open}
        title="Убрать Анну из учеников?"
        confirmLabel="Убрать"
        cancelLabel="Отмена"
        onConfirm={() => close('да')}
        onCancel={() => close('нет')}
      >
        Она потеряет доступ ко всему, чем вы с ней поделились.
      </ConfirmDialog>
    </div>
  );
}

/** Opened by a button, and focus returns to that button when it closes. */
export const OpenedByAButton: Story = { args: { open: false }, render: () => <Asked /> };
