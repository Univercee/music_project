import type { Meta, StoryObj } from '@storybook/react-vite';

import { Card } from './Card';

const meta = {
  title: 'Components/Card',
  component: Card,
  args: { tone: 'surface', radius: 'lg', children: <span className="hs-label">Содержимое карточки</span> },
  argTypes: {
    tone: { control: 'inline-radio', options: ['surface', 'sunken', 'inverse'] },
    radius: { control: 'inline-radio', options: ['md', 'lg'] },
  },
} satisfies Meta<typeof Card>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Surface: Story = {};
export const Sunken: Story = { args: { tone: 'sunken' } };

/** The dark accent surface: no more than one on a screen. */
export const Inverse: Story = { args: { tone: 'inverse' } };
