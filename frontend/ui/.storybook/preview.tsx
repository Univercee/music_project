import type { Decorator, Preview } from '@storybook/react-vite';

import '../src/styles/fonts.css';
import '../src/styles/index.css';
import './preview.css';
import { BREAKPOINTS, DEVICES } from '../src/tokens';

/**
 * The toolbar's device: `auto` leaves the sizes to the width of the canvas, any
 * other value pins them for the story, the way `data-device` does in an application.
 */
export const withDevice: Decorator = (Story, context) => {
  const device: unknown = context.globals.device;
  if (device === 'desktop' || device === 'tablet' || device === 'mobile') {
    return (
      <div data-device={device}>
        <Story />
      </div>
    );
  }
  return <Story />;
};

const preview: Preview = {
  tags: ['autodocs'],
  decorators: [withDevice],
  globalTypes: {
    device: {
      description: 'Device the sizes are taken for',
      toolbar: {
        title: 'Device',
        icon: 'mobile',
        dynamicTitle: true,
        items: [{ value: 'auto', title: 'Auto (by width)' }, ...DEVICES.map((device) => ({ value: device, title: device }))],
      },
    },
  },
  initialGlobals: { device: 'auto' },
  parameters: {
    layout: 'padded',
    controls: { expanded: true },
    // The canvas widths are the kit's own reference widths.
    viewport: {
      options: Object.fromEntries(
        DEVICES.map((device) => [
          device,
          { name: `${device} · ${BREAKPOINTS[device].width}`, styles: { width: `${BREAKPOINTS[device].width}px`, height: '900px' } },
        ]),
      ),
    },
    options: {
      storySort: { order: ['Foundations', 'Components', 'Screens'] },
    },
  },
};

export default preview;
