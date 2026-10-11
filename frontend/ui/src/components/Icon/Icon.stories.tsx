import type { Meta, StoryObj } from '@storybook/react-vite';

import { Icon } from './Icon';
import { ICON_NAMES } from './icons';

const meta = {
  title: 'Components/Icon',
  component: Icon,
  args: { name: 'mic', size: 24 },
  argTypes: { name: { control: 'select', options: ICON_NAMES } },
} satisfies Meta<typeof Icon>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Without `label` it is decoration, hidden from assistive technology. */
export const Default: Story = {};

/** With `label` it is an image with a name. */
export const Named: Story = { args: { label: 'Микрофон', size: 32 } };

/** It takes the colour of the text around it. */
export const Coloured: Story = {
  render: (args) => (
    <span style={{ color: 'var(--hs-color-primary-default)' }}>
      <Icon {...args} />
    </span>
  ),
};

/** Every glyph of the kit, on its 24 × 24 grid. */
export const All: Story = {
  render: (args) => (
    <ul style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(112px, 1fr))', gap: 12, margin: 0, padding: 0, listStyle: 'none' }}>
      {ICON_NAMES.map((name) => (
        <li key={name} className="hs-caption" style={{ display: 'grid', justifyItems: 'center', gap: 8, padding: 16, borderRadius: 'var(--hs-radius-md)', background: 'var(--hs-color-bg-sunken)' }}>
          <Icon {...args} name={name} />
          {name}
        </li>
      ))}
    </ul>
  ),
};
