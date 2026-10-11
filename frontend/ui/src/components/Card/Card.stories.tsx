import type { Meta, StoryObj } from '@storybook/react-vite';

import { Card } from './Card';

const meta = {
  title: 'Components/Card',
  component: Card,
  args: { tone: 'surface', radius: 'lg', children: <span className="hs-label">Содержимое карточки</span> },
  argTypes: {
    tone: { control: 'inline-radio', options: ['surface', 'sunken', 'inverse'] },
    radius: { control: 'inline-radio', options: ['md', 'lg'] },
    layout: { control: 'inline-radio', options: ['stack', 'plain'] },
  },
} satisfies Meta<typeof Card>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Surface: Story = {};
export const Sunken: Story = { args: { tone: 'sunken' } };

/** The dark accent surface: no more than one on a screen. */
export const Inverse: Story = { args: { tone: 'inverse' } };

/** `plain`: no column and no gaps of the card's own, for content that spaces itself. */
export const Plain: Story = {
  args: {
    layout: 'plain',
    children: (
      <>
        <h3 className="hs-h3" style={{ margin: '0 0 4px' }}>
          Заголовок
        </h3>
        <p className="hs-body" style={{ margin: 0 }}>
          Текст сразу под заголовком, без общего шага карточки.
        </p>
      </>
    ),
  },
};
