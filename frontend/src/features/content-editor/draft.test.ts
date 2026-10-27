import { describe, expect, it } from 'vitest';

import {
  clone,
  emptyText,
  freshId,
  missingTexts,
  moved,
  replaced,
  sameContent,
  SLUG,
  textIn,
  without,
} from './draft';

describe('lists', () => {
  const letters = ['a', 'b', 'c'];

  it('moves an item without touching the original', () => {
    expect(moved(letters, 0, 1)).toEqual(['b', 'a', 'c']);
    expect(moved(letters, 2, -1)).toEqual(['a', 'c', 'b']);
    expect(moved(letters, 0, 2)).toEqual(['b', 'c', 'a']);
    expect(letters).toEqual(['a', 'b', 'c']);
  });

  it('leaves the list as it is when a move would leave it', () => {
    expect(moved(letters, 0, -1)).toEqual(letters);
    expect(moved(letters, 2, 1)).toEqual(letters);
    expect(moved(letters, 7, -1)).toEqual(letters);
  });

  it('removes and replaces by position', () => {
    expect(without(letters, 1)).toEqual(['a', 'c']);
    expect(replaced(letters, 1, 'x')).toEqual(['a', 'x', 'c']);
  });
});

describe('ids', () => {
  it('accepts lower-case words joined by hyphens', () => {
    for (const id of ['chords', 'minor-scales', 'lesson-2', '7th']) expect(SLUG.test(id)).toBe(true);
    for (const id of ['', 'Chords', 'minor scales', 'a_b', '-a', 'a-', 'a--b', 'урок']) {
      expect(SLUG.test(id)).toBe(false);
    }
  });

  it('finds an id nobody uses yet', () => {
    expect(freshId('step', [])).toBe('step-1');
    expect(freshId('step', ['staff', 'clef'])).toBe('step-3');
    expect(freshId('step', ['step-3', 'x'])).toBe('step-4');
  });
});

describe('texts', () => {
  it('starts a text with a slot per language', () => {
    expect(emptyText(['en', 'ru'])).toEqual({ $t: { en: '', ru: '' } });
  });

  it('shows a text in the wanted language, or in any language it has', () => {
    const texts = { en: 'Staff', ru: '', zh: '五线谱' };
    expect(textIn(texts, 'zh')).toBe('五线谱');
    expect(textIn(texts, 'ru')).toBe('Staff');
    expect(textIn({ en: ' ', ru: '' }, 'ru', 'lesson-1')).toBe('lesson-1');
    expect(textIn(undefined, 'ru', 'lesson-1')).toBe('lesson-1');
  });
});

describe('drafts', () => {
  it('copies deeply', () => {
    const template = { text: { $t: { en: '' } }, items: [1, 2] };
    const copy = clone(template);
    copy.text.$t.en = 'changed';
    copy.items.push(3);
    expect(template).toEqual({ text: { $t: { en: '' } }, items: [1, 2] });
  });

  it('compares by content', () => {
    expect(sameContent({ a: [1, { b: 2 }] }, { a: [1, { b: 2 }] })).toBe(true);
    expect(sameContent({ a: 1 }, { a: 2 })).toBe(false);
  });
});

describe('texts left to write', () => {
  const draft = {
    title: { $key: 'title', $t: { en: 'Staff', ru: '' } },
    steps: [
      { title: { $t: { en: 'One', ru: 'Один' } } },
      { title: { $t: { en: '  ' } }, blocks: [{ text: { $t: { en: 'Text', ru: 'Текст' } } }] },
    ],
    minutes: 40,
  };

  it('counts the empty texts of a language, wherever they are in the draft', () => {
    expect(missingTexts(draft, 'en')).toBe(1); // blank is empty
    expect(missingTexts(draft, 'ru')).toBe(2); // so is a language a text lacks
    expect(missingTexts(draft, 'zh')).toBe(4);
  });

  it('finds nothing to write where there are no texts', () => {
    expect(missingTexts({ steps: [], minutes: 40 }, 'en')).toBe(0);
    expect(missingTexts(null, 'en')).toBe(0);
  });
});
