import type { StorybookConfig } from '@storybook/react-vite';

// Stories live beside what they show: a component's in its folder, the
// foundations' and the sample screen's in src/showcase.
const config: StorybookConfig = {
  framework: '@storybook/react-vite',
  stories: ['../src/**/*.stories.tsx'],
  addons: ['@storybook/addon-docs', '@storybook/addon-a11y'],
  core: { disableTelemetry: true },
};

export default config;
