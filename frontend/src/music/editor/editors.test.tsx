/** The pickers and editors authors write music with, driven by pointer and by keyboard. */
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import type { RhythmValue, Score } from '@/shared/api/types';
import { createFakeRenderer, renderWithMusic, xOf, yOf } from '@/test/harness';
import { choose } from '@/test/select';

import { NoteListPicker, NotePicker } from './NotePicker';
import { RhythmPatternEditor } from './RhythmPatternEditor';
import { ScoreEditor } from './ScoreEditor';

/** Holds the value like a form does, and keeps every value it was given. */
function hold<Value>(initial: Value) {
  const history: Value[] = [initial];
  const useValue = () => {
    const [value, setValue] = useState(initial);
    return [
      value,
      (next: Value) => {
        history.push(next);
        setValue(next);
      },
    ] as const;
  };
  return { history, useValue, last: () => history.at(-1)! };
}

describe('the note picker', () => {
  function show(initial: string) {
    const held = hold(initial);
    function Host() {
      const [value, setValue] = held.useValue();
      return <NotePicker label="Root" value={value} onChange={setValue} />;
    }
    renderWithMusic(<Host />);
    return { ...held, user: userEvent.setup() };
  }

  it('shows a note as its name, accidental and octave', () => {
    show('F#4');
    const picker = within(screen.getByRole('group', { name: 'Root' }));
    expect(picker.getByRole('combobox', { name: 'Note name' })).toHaveTextContent('F');
    expect(picker.getByRole('combobox', { name: 'Accidental' })).toHaveTextContent('♯ sharp');
    expect(picker.getByRole('combobox', { name: 'Octave' })).toHaveTextContent('4');
  });

  it('changes one part and keeps the others', async () => {
    const { last, user } = show('F#4');
    await choose(user, screen.getByRole('combobox', { name: 'Note name' }), 'A');
    expect(last()).toBe('A#4');
    await choose(user, screen.getByRole('combobox', { name: 'Accidental' }), '♭ flat');
    expect(last()).toBe('Ab4');
    await choose(user, screen.getByRole('combobox', { name: 'Octave' }), '2');
    expect(last()).toBe('Ab2');
    await choose(user, screen.getByRole('combobox', { name: 'Accidental' }), '𝄪 double sharp');
    expect(last()).toBe('A##2');
  });

  it('offers an octave it would not usually, when the note has it', () => {
    show('C0');
    expect(screen.getByRole('combobox', { name: 'Octave' })).toHaveTextContent('0');
  });

  it('starts from middle C when the value is not a note yet', async () => {
    const { last, user } = show('');
    expect(screen.getByRole('combobox', { name: 'Note name' })).toHaveTextContent('C');
    await choose(user, screen.getByRole('combobox', { name: 'Note name' }), 'E');
    expect(last()).toBe('E4');
  });
});

describe('a list of notes', () => {
  function show(initial: string[], limits: { min?: number; max?: number } = {}) {
    const held = hold(initial);
    function Host() {
      const [value, setValue] = held.useValue();
      return <NoteListPicker label="Chord" value={value} onChange={setValue} {...limits} />;
    }
    renderWithMusic(<Host />);
    return { ...held, user: userEvent.setup() };
  }

  it('adds a note like the last one, changes any, removes any', async () => {
    const { last, user } = show(['C4', 'E4']);
    await user.click(screen.getByRole('button', { name: 'Add a note' }));
    expect(last()).toEqual(['C4', 'E4', 'E4']);
    const third = within(screen.getByRole('group', { name: 'Note 3' }));
    await choose(user, third.getByRole('combobox', { name: 'Note name' }), 'G');
    expect(last()).toEqual(['C4', 'E4', 'G4']);
    await user.click(screen.getByRole('button', { name: 'Remove note 1' }));
    expect(last()).toEqual(['E4', 'G4']);
  });

  it('keeps within its limits', async () => {
    const { user } = show(['C4'], { min: 1, max: 2 });
    expect(screen.getByRole('button', { name: 'Remove note 1' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Add a note' }));
    expect(screen.getByRole('button', { name: 'Add a note' })).toBeDisabled();
  });
});

describe('the symbols of note values', () => {
  it('bring the notation font with them, where no staff is drawn beside them', async () => {
    // Rhythm cells and palettes have no staff: nothing but the symbols asks for the
    // renderer, and it is the renderer that registers the font they are written in.
    const { renderer, drawn } = createFakeRenderer();
    const ready = vi.spyOn(renderer, 'ready');
    const loader = vi.fn(async () => {
      await renderer.ready();
      return renderer;
    });
    renderWithMusic(
      <RhythmPatternEditor label="Cell 1" value={[{ dur: 'q', dots: 0, rest: false }, { dur: '8', dots: 0, rest: false }]} onChange={() => {}} maxDots={1} />,
      { loader },
    );
    const symbol = screen.getByRole('button', { name: 'Add: quarter note' }).firstElementChild!;
    expect(symbol).toHaveClass('music-glyph');
    expect(symbol.textContent).toBe('\uE1D5');
    await waitFor(() => expect(ready).toHaveBeenCalled());
    expect(loader).toHaveBeenCalled();
    // The font was asked for, and no staff was drawn to get it.
    expect(drawn).toHaveLength(0);
  });
});

describe('the rhythm editor', () => {
  function show(initial: RhythmValue[], props: { time?: string; unique?: boolean } = {}) {
    const held = hold(initial);
    function Host() {
      const [value, setValue] = held.useValue();
      return <RhythmPatternEditor label="Rhythm" value={value} onChange={setValue} {...props} />;
    }
    renderWithMusic(<Host />);
    return { ...held, user: userEvent.setup() };
  }

  it('adds the chosen value to the end: plain, dotted or silent', async () => {
    const { last, user } = show([], { time: '4/4' });
    expect(screen.getByText(/Nothing yet/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Add: quarter note' }));
    await user.click(screen.getByRole('button', { name: 'No dot' }));
    await user.click(screen.getByRole('button', { name: 'Add: dotted quarter note' }));
    await user.click(screen.getByRole('button', { name: 'Dotted' })); // now double dotted
    await user.click(screen.getByRole('button', { name: 'Double dotted' })); // and back to none
    await user.click(screen.getByRole('button', { name: 'Rests' }));
    await user.click(screen.getByRole('button', { name: 'Add: eighth note rest' }));
    expect(last()).toEqual([
      { dur: 'q', dots: 0, rest: false },
      { dur: 'q', dots: 1, rest: false },
      { dur: '8', dots: 0, rest: true },
    ]);
    expect(screen.getByText('Beats: 3 (measures: 0.75)')).toBeVisible();
  });

  it('takes any value out again, and clears', async () => {
    const { last, user } = show(
      [
        { dur: 'q', dots: 0, rest: false },
        { dur: 'h', dots: 0, rest: false },
        { dur: 'q', dots: 0, rest: true },
      ],
      { time: '4/4' },
    );
    await user.click(screen.getByRole('button', { name: 'Remove value 2: half note' }));
    expect(last().map((value) => value.dur)).toEqual(['q', 'q']);
    await user.click(screen.getByRole('button', { name: 'Clear' }));
    expect(last()).toEqual([]);
  });

  it('draws the rhythm on a staff as it grows', async () => {
    const { renderer, last: drawn } = createFakeRenderer();
    const held = hold<RhythmValue[]>([{ dur: 'h', dots: 0, rest: false }]);
    function Host() {
      const [value, setValue] = held.useValue();
      return <RhythmPatternEditor label="Rhythm" time="2/4" value={value} onChange={setValue} />;
    }
    renderWithMusic(<Host />, { renderer });
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Add: quarter note' }));
    await waitFor(() => expect(drawn().measures).toHaveLength(2));
    expect(drawn()).toMatchObject({ clef: 'percussion', time: '2/4' });
  });

  it('as a set, holds each value once and counts no beats', async () => {
    const { last, user } = show([{ dur: 'q', dots: 0, rest: false }], { unique: true });
    expect(screen.getByRole('button', { name: 'Add: quarter note' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Add: half note' }));
    expect(last()).toHaveLength(2);
    expect(screen.queryByText(/Beats:/)).not.toBeInTheDocument();
  });
});

describe('the score editor', () => {
  const empty: Score = { clef: 'treble', key: 'C', time: null, measures: [[]] };
  const melody: Score = {
    clef: 'treble',
    key: 'C',
    time: '4/4',
    measures: [
      [
        { keys: ['C4'], dur: 'q', dots: 0, rest: false },
        { keys: ['D4'], dur: 'q', dots: 0, rest: false },
        { keys: ['E4'], dur: 'h', dots: 0, rest: false },
      ],
    ],
  };

  function show(initial: Score) {
    const held = hold(initial);
    const fake = createFakeRenderer();
    function Host() {
      const [value, setValue] = held.useValue();
      return <ScoreEditor label="Melody" value={value} onChange={setValue} />;
    }
    renderWithMusic(<Host />, { renderer: fake.renderer });
    const keys = () => held.last().measures.flat().map((note) => (note.keys ?? []).join('+') || 'rest');
    return { ...held, fake, keys, user: userEvent.setup() };
  }

  const staff = () => screen.getByRole('group', { name: /Staff for writing music/ });
  /** Click the staff over the nth place (a note, or the empty one after the last) at a staff position. */
  const clickStaff = (place: number, position: number) =>
    fireEvent.pointerUp(staff(), { button: 0, clientX: xOf(place), clientY: yOf(position) });

  it('writes notes of the chosen value where the staff is clicked', async () => {
    const { last, keys, fake, user } = show(empty);
    await waitFor(() => expect(fake.drawn.length).toBeGreaterThan(0));
    clickStaff(0, 8); // the bottom line of the treble staff: E4
    await waitFor(() => expect(keys()).toEqual(['E4']));
    await user.click(screen.getByRole('button', { name: 'half note' }));
    clickStaff(1, 0); // the top line: F5
    await waitFor(() => expect(keys()).toEqual(['E4', 'F5']));
    expect(last().measures.flat().map((note) => note.dur)).toEqual(['q', 'h']);
  });

  it('moves a note that is clicked, keeping its value', async () => {
    const { last, keys, fake } = show(melody);
    await waitFor(() => expect(fake.drawn.length).toBeGreaterThan(0));
    clickStaff(2, 4); // the third note, to the middle line: B4
    await waitFor(() => expect(keys()).toEqual(['C4', 'D4', 'B4']));
    expect(last().measures[0]![2]!.dur).toBe('h');
  });

  it('builds a chord in chord mode', async () => {
    const { keys, fake, user } = show(melody);
    await waitFor(() => expect(fake.drawn.length).toBeGreaterThan(0));
    await user.click(screen.getByRole('button', { name: 'Chord' }));
    clickStaff(0, 8); // E4 over the first note, which is C4
    await waitFor(() => expect(keys()[0]).toBe('C4+E4'));
    clickStaff(0, 6); // G4
    await waitFor(() => expect(keys()[0]).toBe('C4+E4+G4'));
    clickStaff(0, 8); // E4 again: taken out
    await waitFor(() => expect(keys()[0]).toBe('C4+G4'));
  });

  it('spells a note as the key signature reads it, unless a sign is chosen', async () => {
    const { keys, fake, user } = show({ ...empty, key: 'G' });
    await waitFor(() => expect(fake.drawn.length).toBeGreaterThan(0));
    clickStaff(0, 0); // F5, which G major reads as F sharp
    await waitFor(() => expect(keys()).toEqual(['F#5']));
    await user.click(screen.getByRole('button', { name: 'Natural' }));
    // The sign applies to the place being edited: the end, so nothing is re-spelled.
    clickStaff(1, 0);
    await waitFor(() => expect(keys()).toEqual(['F#5', 'F5']));
    await user.click(screen.getByRole('button', { name: 'Flat' }));
    clickStaff(2, 4);
    await waitFor(() => expect(keys()).toEqual(['F#5', 'F5', 'Bb4']));
  });

  it('is fully usable from the keyboard', async () => {
    const { last, keys, user } = show(melody);
    staff().focus();
    await user.keyboard('{ArrowLeft}'); // from the end to the third note
    await user.keyboard('{ArrowUp}');
    expect(keys()).toEqual(['C4', 'D4', 'F4']);
    await user.keyboard('{ArrowLeft}{ArrowDown}');
    expect(keys()).toEqual(['C4', 'C4', 'F4']);
    await user.keyboard('4'); // an eighth note
    expect(last().measures.flat()[1]).toMatchObject({ dur: '8', dots: 0 });
    await user.keyboard('.');
    expect(last().measures.flat()[1]).toMatchObject({ dur: '8', dots: 1 });
    await user.keyboard('r');
    expect(keys()).toEqual(['C4', 'rest', 'F4']);
    await user.keyboard('{Delete}');
    expect(keys()).toEqual(['C4', 'F4']);
    // At the end, an arrow starts a new note on the middle line.
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowUp}');
    expect(keys()).toEqual(['C4', 'F4', 'rest']);
  });

  it('names every note in a list, and selects from it', async () => {
    const { keys, user } = show(melody);
    const list = within(screen.getByRole('list', { name: 'The notes, in order' }));
    expect(list.getByRole('button', { name: '1. C4, quarter note' })).toBeVisible();
    expect(list.getByRole('button', { name: '3. E4, half note' })).toBeVisible();
    expect(list.getByRole('button', { name: '+ at the end' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(list.getByRole('button', { name: '2. D4, quarter note' }));
    // The tools now show that note, and act on it.
    expect(screen.getByRole('button', { name: 'quarter note' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(screen.getByRole('button', { name: /^▲/ }));
    expect(keys()).toEqual(['C4', 'E4', 'E4']);
    await user.click(screen.getByRole('button', { name: 'Insert before' }));
    expect(keys()).toEqual(['C4', 'B4', 'E4', 'E4']);
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(keys()).toEqual(['C4', 'E4', 'E4']);
  });

  it('turns a note into a rest and back', async () => {
    const { keys, user } = show(melody);
    await user.click(screen.getByRole('button', { name: '1. C4, quarter note' }));
    await user.click(screen.getByRole('button', { name: 'Rest' }));
    expect(keys()).toEqual(['rest', 'D4', 'E4']);
    expect(screen.getByRole('button', { name: '1. quarter note rest' })).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Rest' }));
    expect(keys()).toEqual(['B4', 'D4', 'E4']);
  });

  it('deals the notes into measures and says when one does not add up', async () => {
    const { last, user } = show(melody);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    staff().focus();
    await user.keyboard('{ArrowUp}'); // a fifth quarter-length note: a second measure, not full
    expect(last().measures.map((measure) => measure.length)).toEqual([3, 1]);
    expect(screen.getByRole('status')).toHaveTextContent('Measure 2 is not full: 1 beats of 4.');
    await user.click(screen.getByRole('button', { name: 'Fill with rests' }));
    expect(last().measures[1]!.map((note) => `${note.dur}${'.'.repeat(note.dots ?? 0)}`)).toEqual([
      'q',
      'h.',
    ]);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    // A whole note in three-four time cannot fit: reported, not refused.
    await choose(user, screen.getByRole('combobox', { name: 'Time signature' }), '3/4');
    expect(screen.getAllByRole('status')[0]).toHaveTextContent(/Measure 1 is too long/);
  });

  it('changes the clef, the key and the time signature around the notes', async () => {
    const { last, user } = show(melody);
    await choose(user, screen.getByRole('combobox', { name: 'Clef' }), 'Bass clef');
    await choose(user, screen.getByRole('combobox', { name: 'Key' }), 'B♭');
    await choose(user, screen.getByRole('combobox', { name: 'Time signature' }), 'none (free notes)');
    expect(last()).toMatchObject({ clef: 'bass', key: 'Bb', time: null });
    expect(last().measures).toHaveLength(1);
    expect(last().measures[0]).toHaveLength(3);
  });

  it('on a rhythm staff writes values only: no pitch to choose', async () => {
    const { keys, fake } = show({ ...empty, clef: 'percussion', time: '2/4' });
    await waitFor(() => expect(fake.drawn.length).toBeGreaterThan(0));
    clickStaff(0, 0);
    await waitFor(() => expect(keys()).toEqual(['B4']));
    expect(screen.queryByRole('button', { name: 'Chord' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^▲/ })).toBeDisabled();
  });

  it('draws the note being edited apart, and an empty place to write the next', async () => {
    const { fake, user } = show(melody);
    await waitFor(() => expect(fake.drawn.length).toBeGreaterThan(0));
    // A full measure: the empty place opens a new one.
    expect(fake.last().measures).toHaveLength(2);
    expect(fake.last().measures[1]).toEqual([
      expect.objectContaining({ empty: true, state: 'active' }),
    ]);
    await user.click(screen.getByRole('button', { name: '1. C4, quarter note' }));
    await waitFor(() => expect(fake.last().measures[0]![0]).toMatchObject({ state: 'active' }));
    expect(fake.last().measures[1]![0]!.state).toBeUndefined();
  });

  it('clears everything', async () => {
    const { last, user } = show(melody);
    await user.click(screen.getByRole('button', { name: 'Clear' }));
    expect(last().measures).toEqual([[]]);
    expect(screen.getByRole('button', { name: 'Delete' })).toBeDisabled();
  });
});
