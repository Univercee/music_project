/** The stylesheet and the token table say the same thing, three times over. */
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import { BREAKPOINTS, COLOR_GROUPS, DEVICE_TOKENS, DEVICES, deviceForWidth, RADII, SHADOWS, SPACING } from './tokens';

// Not `new URL(path, import.meta.url)`: Vite rewrites that into an asset URL.
const css = readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), 'styles/tokens.css'), 'utf8');

/** The custom properties declared in the first rule that follows a marker. */
function declarations(after: string): Record<string, string> {
  const start = css.indexOf(after);
  expect(start, after).toBeGreaterThan(-1);
  const open = css.indexOf('{', start + after.length - 1);
  const body = css.slice(open + 1, css.indexOf('}', open));
  return Object.fromEntries([...body.matchAll(/--hs-([\w-]+):\s*([^;]+);/g)].map((match) => [match[1]!, match[2]!.trim()]));
}

describe('device values', () => {
  const byViewport = {
    desktop: declarations('/* ---- device values: by viewport */\n:root {'),
    tablet: declarations('@media (max-width: 1279px) {\n  :root {'),
    mobile: declarations('@media (max-width: 767px) {\n  :root {'),
  };

  it.each(DEVICES)('are the same for the %s viewport, for a pinned subtree and in the table', (device) => {
    const pinned = declarations(`[data-device='${device}'] {`);
    expect(pinned).toEqual(byViewport[device]);
    expect(DEVICE_TOKENS[device]).toEqual(pinned);
  });

  it('name the same tokens on every device: none can be left at another device’s value', () => {
    const names = Object.keys(DEVICE_TOKENS.desktop).sort();
    expect(Object.keys(DEVICE_TOKENS.tablet).sort()).toEqual(names);
    expect(Object.keys(DEVICE_TOKENS.mobile).sort()).toEqual(names);
  });

  it('give touch devices targets of at least 44 px', () => {
    expect(parseInt(DEVICE_TOKENS.mobile['icon-button-size']!)).toBeGreaterThanOrEqual(44);
    expect(parseInt(DEVICE_TOKENS.mobile['field-height']!)).toBeGreaterThanOrEqual(44);
  });

  it('switch at the limits the breakpoints name', () => {
    expect(css).toContain(`--hs-breakpoint-tablet: ${BREAKPOINTS.tablet.width}px`);
    expect(css).toContain(`--hs-breakpoint-desktop: ${BREAKPOINTS.desktop.width}px`);
    expect([0, 390, 767].map(deviceForWidth)).toEqual(['mobile', 'mobile', 'mobile']);
    expect([768, 1024, 1279].map(deviceForWidth)).toEqual(['tablet', 'tablet', 'tablet']);
    expect([1280, 1920].map(deviceForWidth)).toEqual(['desktop', 'desktop']);
  });
});

describe('the base stylesheet', () => {
  const read = (path: string) => readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), path), 'utf8');

  it('sizes everything with its padding included: the components are built on that', () => {
    expect(read('styles/base.css')).toMatch(/\*,\s*\*::before,\s*\*::after \{\s*box-sizing: border-box;/);
    expect(read('styles/index.css')).toContain("@import './base.css';");
  });

  it('styles every scrollbar from tokens, with a fallback for browsers without the standard properties', () => {
    const base = read('styles/base.css');
    expect(base).toMatch(/\* \{\s*scrollbar-width: thin;\s*scrollbar-color: var\(--hs-scrollbar-thumb\) var\(--hs-scrollbar-track\);/);
    expect(base).toContain('@supports not (scrollbar-color: auto)');
    expect(base).toContain('::-webkit-scrollbar-thumb');
    for (const name of ['size', 'thumb', 'thumb-hover', 'track']) expect(css).toContain(`--hs-scrollbar-${name}:`);
    // The thumb is a colour of the kit, not one of its own.
    expect(css).toMatch(/--hs-scrollbar-thumb: var\(--hs-color-[\w-]+\);/);
  });

  it('draws the browser\'s own controls in the kit\'s colours, under any system theme', () => {
    const forms = read('styles/forms.css');
    expect(read('styles/index.css')).toContain("@import './forms.css';");
    // Light only: a dark system theme must not turn unchecked boxes black.
    expect(forms).toMatch(/:root \{\s*color-scheme: light;/);
    for (const control of ["input[type='checkbox']", "input[type='radio']", "input[type='range']", 'select:not([multiple], [size])']) {
      expect(forms, control).toContain(control);
    }
    // A box that is not checked is the surface with a border, never a fill of its own.
    expect(forms).toMatch(/input\[type='radio'\] \{\s*appearance: none;[^}]*background: var\(--hs-color-bg-surface\);/);
    expect(forms).toMatch(/:checked \{\s*border-color: var\(--hs-color-primary-default\);\s*background: var\(--hs-color-primary-default\);/);
    // Colours come from tokens: the one literal is the chevron inside a data URI.
    expect(forms.replace(/url\("data:[^"]*"\)/g, '')).not.toMatch(/#[0-9a-f]{3,8}\b/i);
  });

  it('does not leave that to the page that shows the kit', () => {
    // Storybook and the application do not load the showcase's stylesheets.
    for (const sheet of ['showcase/page.css', 'showcase/showcase.module.css', 'showcase/screen.module.css']) {
      expect(read(sheet), sheet).not.toContain('box-sizing');
    }
  });
});

describe('the lists the showcase prints', () => {
  it('name only tokens the stylesheet declares', () => {
    const declared = new Set([...css.matchAll(/--hs-([\w-]+):/g)].map((match) => match[1]));
    const listed = [
      ...COLOR_GROUPS.flatMap((group) => group.tokens.map((token) => `color-${token}`)),
      ...SPACING.map((step) => `spacing-${step}`),
      ...RADII.map((radius) => `radius-${radius}`),
      ...SHADOWS,
    ];
    expect(listed.filter((name) => !declared.has(name))).toEqual([]);
  });

  it('show every semantic colour there is', () => {
    const declared = [...css.matchAll(/--hs-color-([\w-]+):/g)].map((match) => match[1]!);
    const shown = new Set(COLOR_GROUPS.flatMap((group) => group.tokens));
    // text-on-primary is the same white as text-on-inverse: shown once.
    expect(declared.filter((name) => !shown.has(name))).toEqual(['text-on-primary']);
  });

  it('has a colour for failure and one for caution, each with a container to sit on', () => {
    for (const state of ['danger', 'warning']) {
      for (const part of ['default', 'container', 'on-container']) expect(css).toContain(`--hs-color-${state}-${part}:`);
    }
  });

  it('every semantic colour refers to the palette, never to a raw value', () => {
    for (const match of css.matchAll(/--hs-color-[\w-]+:\s*([^;]+);/g)) expect(match[1]).toMatch(/^var\(--hs-palette-[\w-]+\)$/);
  });

  it('type shorthands are declared for pinned subtrees too', () => {
    expect(css).toMatch(/:root,\n\[data-device\] \{\n\s+--hs-type-display:/);
  });
});
