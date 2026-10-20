import { LOGO_BARS } from '@easymusic/ui';
import { describe, expect, it } from 'vitest';

import favicon from '../public/favicon.svg?raw';

import page from './index.html?raw';

// One mark everywhere: the bars of the UI kit's logo, wherever it is drawn outside React.

/** Each <line> of a drawing, as the kit describes a bar: [x, half of its height]. */
const barsOf = (svg: string) =>
  [...svg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"/g)].map(([, x1, y1, , y2]) => [
    Number(x1),
    (Number(y2) - Number(y1)) / 2,
  ]);

const expected = LOGO_BARS.map(([x, half]) => [x, half]);

describe('the logo', () => {
  it('is the kit’s in the favicon', () => {
    expect(barsOf(favicon)).toEqual(expected);
  });

  it('is the kit’s on the static front page, in its bar and at its foot', () => {
    const marks = page.match(/<svg class="logo-mark"[\s\S]*?<\/svg>/g) ?? [];
    expect(marks).toHaveLength(2);
    for (const mark of marks) expect(barsOf(mark)).toEqual(expected);
  });
});
