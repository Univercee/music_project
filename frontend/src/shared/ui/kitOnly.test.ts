import { describe, expect, it } from 'vitest';

// The application's fields are the UI kit's (TextField, TextArea, Select, Checkbox,
// Radio, Toggle, Slider, SearchField), through shared/ui: one look, one behaviour, and
// a place in Storybook for each. A form control of the browser's own fails this test.
const sources = import.meta.glob<string>(['/src/**/*.tsx', '!/src/**/*.test.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
});

describe('the fields of the application', () => {
  it('are the kit’s, not the browser’s own', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(50);
    const raw = Object.entries(sources)
      .filter(([, text]) => /<(input|select|textarea)\b/.test(text))
      .map(([path]) => path);
    expect(raw, 'use the kit through @/shared/ui/primitives').toEqual([]);
  });
});
