import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { ItemResult, PublicExercise } from '@/shared/api/types';
import { createFakeEngine, createFakeRenderer, renderWithMusic, xOf, yOf } from '@/test/harness';

import { ExerciseView, type ExerciseViewProps } from './ExerciseView';

function show(exercise: PublicExercise, props: Partial<ExerciseViewProps> = {}, harness = {}) {
  const onSubmit = vi.fn();
  renderWithMusic(
    <ExerciseView
      exercise={exercise}
      result={null}
      feedback="immediate"
      sending={false}
      waiting={false}
      onSubmit={onSubmit}
      {...props}
    />,
    harness,
  );
  return { onSubmit, user: userEvent.setup() };
}

const intervalEar: PublicExercise = {
  type: 'interval-ear',
  prompt: { text: null, params: {} },
  stimuli: [
    {
      kind: 'audio',
      audio: { tempo: 66, timbre: 'piano', events: [], countInBeats: 0, beat: 1 },
    },
  ],
  response: {
    kind: 'choice',
    multiple: false,
    options: [
      { id: 'm3', music: 'interval:m3' },
      { id: 'M3', music: 'interval:M3' },
    ],
  },
};

const graded = (overrides: Partial<ItemResult>): ItemResult => ({
  answer: { kind: 'choice', selected: ['m3'] },
  tries: 1,
  revealed: true,
  score: 0,
  correct: false,
  solution: { kind: 'choice', selected: ['M3'] },
  details: {},
  ...overrides,
});

describe('ExerciseView', () => {
  it('submits the chosen option', async () => {
    const { onSubmit, user } = show(intervalEar);
    expect(screen.getByRole('heading')).toHaveTextContent('Which interval do you hear?');
    const check = screen.getByRole('button', { name: 'Check' });
    expect(check).toBeDisabled();

    // Terms come from the glossary, with their abbreviation.
    await user.click(screen.getByRole('radio', { name: /major third.*M3/ }));
    await user.click(check);
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'choice', selected: ['M3'] });
  });

  it('shows the verdict and the solution once graded', () => {
    show(intervalEar, { result: graded({}) });
    expect(screen.getByText('Not quite')).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: /minor third/ })).toBeChecked();
    expect(screen.getByRole('radio', { name: /major third/ })).toHaveTextContent('✓');
    expect(screen.queryByRole('button', { name: 'Check' })).not.toBeInTheDocument();
    for (const option of screen.getAllByRole('radio')) expect(option).toBeDisabled();
  });

  it('keeps a test answer editable until the results are revealed', async () => {
    const saved: ItemResult = { answer: { kind: 'choice', selected: ['m3'] }, tries: 1, revealed: false };
    const { onSubmit, user } = show(intervalEar, { feedback: 'on_finish', result: saved });
    expect(screen.getByText(/Your answer is saved/)).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: /minor third/ })).toBeChecked();
    expect(screen.queryByText('Not quite')).not.toBeInTheDocument();

    const change = screen.getByRole('button', { name: 'Change answer' });
    expect(change).toBeDisabled(); // nothing changed yet
    await user.click(screen.getByRole('radio', { name: /major third/ }));
    await user.click(change);
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'choice', selected: ['M3'] });
  });

  it('says so while an answer waits for the network', () => {
    show(intervalEar, { waiting: true });
    expect(screen.getByText(/No connection/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled();
  });

  it('builds the default prompt from music tokens', () => {
    show({
      type: 'interval-build',
      prompt: { text: null, params: { interval: 'interval:M3', root: 'note:D4', direction: 'up' } },
      response: { kind: 'keyboard', low: 'C4', high: 'B4', maxNotes: 1, fixed: ['D4'] },
    });
    expect(screen.getByRole('heading')).toHaveTextContent('Build a major third up from D4.');
  });

  it('prefers custom wording and renders its tokens', () => {
    show({ ...intervalEar, prompt: { text: 'Is it a {{interval:m3}}?', params: {} } });
    expect(screen.getByRole('heading')).toHaveTextContent('Is it a minor third?');
  });
});

describe('staff response', () => {
  const notePlace: PublicExercise = {
    type: 'note-place',
    prompt: { text: null, params: { note: 'note:G4' } },
    response: { kind: 'staff', mode: 'single', clef: 'treble', key: 'C', accidentals: true },
  };

  it('turns a click on the staff into a note', async () => {
    const fake = createFakeRenderer();
    const { onSubmit, user } = show(notePlace, {}, { renderer: fake.renderer });
    expect(screen.getByRole('heading')).toHaveTextContent('Write the note G4 on the staff.');
    await screen.findByText('score');

    // The second line from the bottom of the treble staff is G4.
    const staff = screen.getByRole('group', { name: /Staff for writing notes/ });
    fireEvent.pointerUp(staff, { clientX: xOf(0), clientY: yOf(6), button: 0 });
    await waitFor(() => expect(fake.last().measures[0]![0]!.keys).toEqual(['G4']));

    await user.click(screen.getByRole('button', { name: 'Check' }));
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'notes', notes: ['G4'] });
  });

  it('applies the chosen accidental and moves by steps', async () => {
    const fake = createFakeRenderer();
    const { onSubmit, user } = show(notePlace, {}, { renderer: fake.renderer });
    await screen.findByText('score');
    const staff = screen.getByRole('group', { name: /Staff for writing notes/ });

    fireEvent.pointerUp(staff, { clientX: xOf(0), clientY: yOf(7), button: 0 }); // F4
    await user.click(screen.getByRole('button', { name: 'Sharp' }));
    await waitFor(() => expect(fake.last().measures[0]![0]!.keys).toEqual(['F#4']));
    await user.click(screen.getByRole('button', { name: 'One step higher' }));
    await user.click(screen.getByRole('button', { name: 'Check' }));
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'notes', notes: ['G#4'] });
  });

  it('asks for every note of a dictation and keeps the given one', async () => {
    const fake = createFakeRenderer();
    const quarter = { dur: 'q', dots: 0, rest: false } as const;
    const { onSubmit, user } = show(
      {
        type: 'melodic-dictation',
        prompt: { text: null, params: {} },
        response: {
          kind: 'staff',
          mode: 'sequence',
          clef: 'treble',
          key: 'C',
          time: '4/4',
          fixed: ['C4'],
          measures: [[quarter, quarter, quarter, quarter]],
          accidentals: false,
        },
      },
      {},
      { renderer: fake.renderer },
    );
    await screen.findByText('score');
    const staff = screen.getByRole('group', { name: /Staff for writing notes/ });
    const check = screen.getByRole('button', { name: 'Check' });

    fireEvent.pointerUp(staff, { clientX: xOf(1), clientY: yOf(9), button: 0 }); // D4
    fireEvent.pointerUp(staff, { clientX: xOf(2), clientY: yOf(8), button: 0 }); // E4
    expect(check).toBeDisabled(); // one note still missing
    // A click near the given first note goes to the nearest note that can be edited.
    fireEvent.pointerUp(staff, { clientX: xOf(3), clientY: yOf(10), button: 0 }); // C4
    await waitFor(() => expect(check).toBeEnabled());

    await user.click(check);
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'notes', notes: ['C4', 'D4', 'E4', 'C4'] });
    expect(fake.last().measures[0]![0]).toMatchObject({ keys: ['C4'], state: 'locked' });
  });
});

describe('keyboard response', () => {
  it('reports the pressed key and sounds it', async () => {
    const audio = createFakeEngine();
    const { onSubmit, user } = show(
      {
        type: 'note-identify',
        prompt: { text: null, params: {} },
        response: { kind: 'keyboard', low: 'C4', high: 'B4', maxNotes: 1 },
      },
      {},
      { engine: audio.engine },
    );
    fireEvent.pointerDown(screen.getByRole('button', { name: 'E4' }));
    await waitFor(() => expect(audio.engine.playNotes).toHaveBeenCalledWith(['E4']));
    await user.click(screen.getByRole('button', { name: 'Check' }));
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'notes', notes: ['E4'] });
  });
});

describe('rhythm builder response', () => {
  const value = (dur: 'h' | 'q' | '8') => ({ dur, dots: 0, rest: false });
  const dictation: PublicExercise = {
    type: 'rhythm-dictation',
    prompt: { text: null, params: {} },
    response: {
      kind: 'rhythm-builder',
      palette: [value('h'), value('q'), value('8')],
      time: '4/4',
      totalBeats: 4,
    },
  };

  it('accepts a rhythm only when the measure is full', async () => {
    const { onSubmit, user } = show(dictation);
    const check = screen.getByRole('button', { name: 'Check' });
    await user.click(screen.getByRole('button', { name: 'half note' }));
    await user.click(screen.getByRole('button', { name: 'quarter note' }));
    expect(check).toBeDisabled();
    expect(screen.getByText('Filled: 3 of 4 beats')).toBeInTheDocument();
    // A half note no longer fits into the one remaining beat.
    expect(screen.getByRole('button', { name: 'half note' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'eighth note' }));
    await user.click(screen.getByRole('button', { name: 'Undo' }));
    await user.click(screen.getByRole('button', { name: 'quarter note' }));
    await user.click(check);
    expect(onSubmit).toHaveBeenCalledWith({
      kind: 'rhythm',
      pattern: [value('h'), value('q'), value('q')],
    });
  });
});

describe('audio stimulus', () => {
  const rhythmDictation: PublicExercise = {
    type: 'rhythm-dictation',
    prompt: { text: null, params: {} },
    stimuli: [
      {
        kind: 'audio',
        maxPlays: 3,
        audio: { tempo: 72, timbre: 'click', events: [], countInBeats: 4, beat: 1 },
      },
    ],
    response: {
      kind: 'rhythm-builder',
      palette: [{ dur: 'q', dots: 0, rest: false }],
      time: '4/4',
      totalBeats: 4,
    },
  };

  it('warns that the count-in clicks are not part of the dictation', () => {
    show(rhythmDictation);
    expect(screen.getByTestId('count-in-notice')).toHaveTextContent(
      'The first 4 clicks are the metronome',
    );
  });

  it('has no such warning when the fragment starts at once', () => {
    show(intervalEar);
    expect(screen.queryByTestId('count-in-notice')).not.toBeInTheDocument();
  });

  it('counts listens by itself outside an attempt', async () => {
    const { user } = show(rhythmDictation);
    expect(screen.getByText('3 listens left')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Listen/ }));
    await waitFor(() => expect(screen.getByText('2 listens left')).toBeInTheDocument());
  });
});

describe('tap response', () => {
  const tapExercise: PublicExercise = {
    type: 'rhythm-tap',
    prompt: { text: null, params: {} },
    response: { kind: 'tap', tempo: 60, time: '4/4', countInBeats: 4, beat: 1, totalBeats: 4 },
  };

  it('records taps on the audio clock, corrected by the calibrated latency', async () => {
    const audio = createFakeEngine();
    const { onSubmit, user } = show(tapExercise, {}, { engine: audio.engine, latencyOffsetMs: 100 });

    // Before the take the learner is told what the first clicks are.
    expect(
      screen.getByText(/The first 4 clicks are the metronome counting in: they are not part of the rhythm/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Start' }));
    const pad = await screen.findByRole('button', { name: /Tap here/ });
    // Four clicks of count-in at 60 bpm: the rhythm starts at 4 s on the audio clock.
    expect(audio.playbacks[0]!.startTime).toBe(4);

    const tapAt = (seconds: number) => {
      audio.setClock(seconds);
      fireEvent.pointerDown(pad);
    };
    tapAt(2); // during the count-in: ignored
    tapAt(4.1);
    tapAt(5.13);
    audio.setClock(6.05);
    fireEvent.keyDown(window, { code: 'Space' }); // the Space key taps too

    // Past the end of the rhythm the take closes by itself.
    await act(async () => {
      audio.setClock(8.5);
      await new Promise((resolve) => setTimeout(resolve, 60));
    });
    expect(await screen.findByText('3 taps recorded.')).toBeInTheDocument();
    expect(audio.playbacks[0]!.stop).toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Check' }));
    expect(onSubmit).toHaveBeenCalledWith({ kind: 'onsets', onsetsMs: [0, 1030, 1950] });
  });

  it('shows where the taps landed after grading', () => {
    show(tapExercise, {
      result: {
        answer: { kind: 'onsets', onsetsMs: [30, 990, 2400] },
        tries: 1,
        revealed: true,
        score: 0.5,
        correct: false,
        solution: { kind: 'onsets', onsetsMs: [0, 1000, 2000, 3000] },
        details: { deviationsMs: [30, -10, null, null] },
      },
    });
    expect(screen.getByText(/On time: 2 of 4/)).toBeInTheDocument();
    expect(screen.getByText(/On average 10 ms late/)).toBeInTheDocument();
    expect(screen.getByText('Partly right: 50%.')).toBeInTheDocument();
  });
});
