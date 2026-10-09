import { describe, expect, it } from 'vitest';

import type { Glossary } from '@/shared/api/types';

import en from '../../../../content/glossary/en.json';
import ru from '../../../../content/glossary/ru.json';
import zh from '../../../../content/glossary/zh.json';

import { createMusicFormatter } from './format';

// Run against the glossaries the course actually ships.
const english = createMusicFormatter(en as Glossary, null);
const russian = createMusicFormatter(ru as Glossary, null);
const chinese = createMusicFormatter(zh as Glossary, null);

describe('note names', () => {
  it('follows each language by default', () => {
    expect(english.note('G4')).toBe('G4');
    expect(russian.note('G4')).toBe('соль первой октавы');
    expect(chinese.note('G4')).toBe('小字一组G');
  });

  it('names notes without an octave', () => {
    expect(english.note('G')).toBe('G');
    expect(russian.note('G')).toBe('соль');
  });

  it('places accidentals the way each language does', () => {
    expect(english.note('F#4')).toBe('F♯4');
    expect(russian.note('F#4')).toBe('фа-диез первой октавы');
    expect(russian.note('Bb')).toBe('си-бемоль');
    expect(chinese.note('F#')).toBe('升F');
  });

  it('lets the learner choose the naming system independently of the language', () => {
    expect(createMusicFormatter(ru as Glossary, 'letters').note('F#4')).toBe('F♯ первой октавы');
    expect(createMusicFormatter(en as Glossary, 'solfege').note('C4')).toBe('do4');
  });
});

describe('terms', () => {
  it('names intervals, chords, scales and durations', () => {
    expect(russian.token('interval:M3')).toBe('большая терция');
    expect(russian.short('interval:M3')).toBe('б3');
    expect(english.token('chord:dom7')).toBe('dominant seventh chord');
    expect(chinese.token('scale:natural-minor')).toBe('自然小调音阶');
    expect(chinese.token('duration:8')).toBe('八分音符');
    expect(chinese.short('duration:8')).toBeUndefined();
  });

  it('routes note tokens to note names', () => {
    expect(russian.token('note:C5')).toBe('до второй октавы');
  });

  it('leaves unknown terms readable', () => {
    expect(english.token('interval:M17')).toBe('M17');
  });
});

describe('text', () => {
  it('replaces every embedded token', () => {
    expect(russian.text('{{interval:M3}} вверх от ноты {{ note:D4 }} — это {{note:F#4}}.')).toBe(
      'большая терция вверх от ноты ре первой октавы — это фа-диез первой октавы.',
    );
  });

  it('leaves text without tokens alone', () => {
    expect(english.text('Lines are counted {from} the bottom.')).toBe(
      'Lines are counted {from} the bottom.',
    );
  });
});

describe('without a glossary', () => {
  const bare = createMusicFormatter(undefined, null);

  it('falls back to the raw values while the glossary loads', () => {
    expect(bare.note('F#4')).toBe('F#4');
    expect(bare.token('interval:m3')).toBe('m3');
    expect(bare.text('a {{interval:P5}} above {{note:C4}}')).toBe('a P5 above C4');
  });
});
