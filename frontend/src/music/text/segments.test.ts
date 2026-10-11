import { describe, expect, it } from 'vitest';

import type { Glossary } from '@/shared/api/types';

import english from '../../../../content/glossary/en.json';
import russian from '../../../../content/glossary/ru.json';
import chinese from '../../../../content/glossary/zh.json';
import { createMusicFormatter } from '../i18n/format';
import { listTerms, termAnchor, type Segment } from './segments';

const en = createMusicFormatter(english as Glossary, null);
const ru = createMusicFormatter(russian as Glossary, null);
const zh = createMusicFormatter(chinese as Glossary, null);

/** A compact picture of a split: plain text as is, notes as <…>, terms as [text|key]. */
const picture = (segments: Segment[]) =>
  segments
    .map((segment) =>
      segment.kind === 'text'
        ? segment.text
        : segment.kind === 'note'
          ? `<${segment.text}>`
          : `[${segment.text}|${segment.term.key}]`,
    )
    .join('');

describe('music tokens', () => {
  it('become notes in the reader’s naming and terms in the reader’s language', () => {
    expect(picture(en.segments('From {{note:C4}} up a {{interval:m3}}.'))).toBe(
      'From <C4> up a [minor third|interval:m3].',
    );
    expect(picture(ru.segments('От {{note:F#4}}: {{chord:maj}}, {{term:treble-clef}}.'))).toBe(
      'От <фа-диез первой октавы>: [мажорное трезвучие|chord:maj], [скрипичный ключ|term:treble-clef].',
    );
    expect(picture(zh.segments('{{note:Bb}}和{{duration:q}}'))).toBe('<降B>和[四分音符|duration:q]');
  });

  it('tolerate spaces inside the braces', () => {
    expect(picture(en.segments('{{ term:sharp }}'))).toBe('[sharp|term:sharp]');
  });

  it('that name nothing are shown as written', () => {
    expect(picture(en.segments('A {{term:nonsense}} here.'))).toBe('A nonsense here.');
    expect(en.segments('{{interval:x9}}')).toEqual([{ kind: 'text', text: 'x9' }]);
  });

  it('are not searched for words: a note name is never marked twice', () => {
    // "фа-диез" holds the word "диез"; as part of a note it stays one piece.
    expect(ru.segments('{{note:F#}}')).toEqual([{ kind: 'note', text: 'фа-диез' }]);
  });
});

describe('the signs', () => {
  it('are found wherever they stand, glued to a letter or alone', () => {
    expect(picture(en.segments('F♯ and B♭, then ♮.'))).toBe(
      'F[♯|term:sharp] and B[♭|term:flat], then [♮|term:natural].',
    );
  });

  it('include the double ones, single characters outside the basic plane or written twice', () => {
    expect(picture(en.segments('𝄪 𝄫 ♯♯ ♭♭'))).toBe(
      '[𝄪|term:double-sharp] [𝄫|term:double-flat] [♯♯|term:double-sharp] [♭♭|term:double-flat]',
    );
    // A surrogate pair is one sign, not two halves.
    expect(en.segments('x𝄪y').map((segment) => segment.text)).toEqual(['x', '𝄪', 'y']);
  });
});

describe('words of the glossary in running text', () => {
  it('are found by name and by listed form, whatever the case', () => {
    expect(picture(en.segments('The Staff has five lines; two staves have ten.'))).toBe(
      'The [Staff|term:staff] has five lines; two [staves|term:staff] have ten.',
    );
  });

  it('take the longest reading', () => {
    expect(picture(en.segments('a major second, then C major'))).toBe(
      'a [major second|interval:M2], then C [major|term:major]',
    );
    expect(picture(en.segments('the treble clef is a clef'))).toBe(
      'the [treble clef|term:treble-clef] is a [clef|term:clef]',
    );
  });

  it('must be whole words', () => {
    expect(picture(en.segments('flatten the notebook; a sharper tiebreak'))).toBe(
      'flatten the notebook; a sharper tiebreak',
    );
    expect(picture(en.segments('(sharp), "flat"; rhythm.'))).toBe(
      '([sharp|term:sharp]), "[flat|term:flat]"; [rhythm|term:rhythm].',
    );
  });

  it('follow Russian endings through the forms with an open end', () => {
    expect(picture(ru.segments('В тональности нет диезов; от малой терции к чистым квинтам.'))).toBe(
      'В [тональности|term:key] нет [диезов|term:sharp]; от [малой терции|interval:m3] к [чистым квинтам|interval:P5].',
    );
  });

  it('let an open end stand for an ending, not for another word', () => {
    // "мажорный" is "мажор" and three letters; "мажорность" would be five.
    expect(picture(ru.segments('мажорный'))).toBe('[мажорный|term:major]');
    expect(picture(ru.segments('мажорность'))).toBe('мажорность');
    expect(picture(ru.segments('чистый пример'))).toBe('чистый пример');
  });

  it('treat е and ё as one letter, in the text and in the glossary alike', () => {
    expect(picture(ru.segments('уменьшенная квинта и уменьшённая квинта'))).toBe(
      '[уменьшенная квинта|interval:d5] и [уменьшённая квинта|interval:d5]',
    );
  });

  it('take a non-breaking space for a space', () => {
    expect(picture(ru.segments('нотный стан'))).toBe('[нотный стан|term:staff]');
  });

  it('need no spaces in Chinese', () => {
    expect(picture(zh.segments('五线谱上的高音谱号和升号'))).toBe(
      '[五线谱|term:staff]上的[高音谱号|term:treble-clef]和[升号|term:sharp]',
    );
  });

  it('never guess at bare note letters', () => {
    expect(picture(en.segments('A and C are on the page'))).toBe('A and C are on the page');
    expect(picture(ru.segments('до и после'))).toBe('до и после');
  });

  it('keep the text exactly: joined back, the pieces are the original', () => {
    const text = 'Два диеза при ключе — это ре мажор; ♭ отменяет бекар.';
    expect(
      ru
        .segments(text)
        .map((segment) => segment.text)
        .join(''),
    ).toBe(text);
  });
});

describe('without a glossary', () => {
  const bare = createMusicFormatter(undefined, null);

  it('tokens are shown by their value and nothing is marked', () => {
    expect(bare.segments('A {{note:C4}} sharp')).toEqual([
      { kind: 'text', text: 'A ' },
      { kind: 'note', text: 'C4' },
      { kind: 'text', text: ' sharp' },
    ]);
    expect(bare.terms()).toEqual([]);
    expect(bare.term('term:sharp')).toBeUndefined();
  });

  it('a glossary from before terms existed marks only what it has', () => {
    const { terms: _dropped, ...old } = english as Glossary;
    const formatter = createMusicFormatter(old as Glossary, null);
    expect(picture(formatter.segments('a sharp minor third'))).toBe(
      'a sharp [minor third|interval:m3]',
    );
  });
});

describe('the list of terms', () => {
  it('has every entry once, with its section and its place on the glossary page', () => {
    const terms = listTerms(english as Glossary);
    expect(new Set(terms.map((term) => term.key)).size).toBe(terms.length);
    const sharp = en.term('term:sharp')!;
    expect(sharp).toMatchObject({ kind: 'term', id: 'sharp', short: '♯', category: 'accidentals' });
    expect(en.term('interval:P5')).toMatchObject({ kind: 'interval', category: undefined });
    expect(termAnchor('interval:P5')).toBe('interval-P5');
    expect(en.token('term:sharp')).toBe('sharp');
  });

  it('gives every term a definition in every language', () => {
    for (const formatter of [en, ru, zh]) {
      for (const term of formatter.terms()) expect(term.definition, term.key).toBeTruthy();
    }
  });
});
