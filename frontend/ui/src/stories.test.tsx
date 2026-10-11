/** Storybook shows the whole kit, and every story of it renders. */
import { readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { composeStories, setProjectAnnotations } from '@storybook/react-vite';
import { render } from '@testing-library/react';
import { beforeAll, describe, expect, it } from 'vitest';

import * as preview from '../.storybook/preview';

type StoryModule = Parameters<typeof composeStories>[0];

const modules = import.meta.glob<StoryModule>('./**/*.stories.tsx', { eager: true });
const project = setProjectAnnotations([preview]);
beforeAll(async () => {
  await project.beforeAll?.();
});

describe('stories', () => {
  it('exist for every component folder of the kit', () => {
    const folders = readdirSync(resolve(dirname(fileURLToPath(import.meta.url)), 'components'), { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name);
    expect(folders.length).toBeGreaterThanOrEqual(16);
    // A component added without stories fails this test by name.
    expect(folders.filter((name) => !(`./components/${name}/${name}.stories.tsx` in modules))).toEqual([]);
  });

  it('have titles that say where they are in the sidebar, none twice', () => {
    const titles = Object.values(modules).map((module) => module.default.title ?? '');
    expect(titles.every((title) => /^(Foundations|Components)\/\w+$/.test(title)), titles.join(', ')).toBe(true);
    expect(new Set(titles).size).toBe(titles.length);
  });

  for (const [path, module] of Object.entries(modules)) {
    describe(module.default.title ?? path, () => {
      const stories = Object.entries(composeStories(module)) as [string, { run: () => Promise<void> }][];
      for (const [name, Story] of stories) {
        it(`renders ${name}`, async () => {
          await Story.run();
          // More than the element the story is mounted in: it drew something.
          expect(document.body.querySelectorAll('*').length).toBeGreaterThan(1);
        });
      }
    });
  }
});

describe('the device toolbar', () => {
  const Probe = () => <span data-testid="probe" />;
  const decorate = (device: string) => preview.withDevice(Probe, { globals: { device } } as unknown as Parameters<typeof preview.withDevice>[1]);

  it('pins a device around the story', () => {
    const { getByTestId } = render(decorate('tablet'));
    expect(getByTestId('probe').parentElement).toHaveAttribute('data-device', 'tablet');
  });

  it('leaves the story to the width of the canvas when set to auto', () => {
    const { getByTestId } = render(decorate('auto'));
    expect(getByTestId('probe').closest('[data-device]')).toBeNull();
  });
});
