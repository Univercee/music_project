import type { Meta, StoryObj } from '@storybook/react-vite';

import type { Device } from '../tokens';

import { Foundations } from './Foundations';
import { Icons } from './Icons';
import { Screen } from './Screen';

/**
 * The parts of the showcase page that are not one component: the tokens
 * everything refers to, and a screen put together from the kit alone.
 */
const meta = {
  title: 'Foundations/Overview',
  parameters: { layout: 'fullscreen' },
  // Whole pages, not a component with props: no generated docs page.
  tags: ['!autodocs'],
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

/** Colour, type, spacing, radii, shadows, breakpoints. */
export const Tokens: Story = { render: () => <Foundations /> };

export const IconSet: Story = { render: () => <Icons /> };

const screen = (device: Device): Story => ({
  render: () => <Screen device={device} fluid={false} />,
});

export const ScreenDesktop: Story = screen('desktop');
export const ScreenTablet: Story = screen('tablet');
export const ScreenMobile: Story = screen('mobile');
