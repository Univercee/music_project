/** The listens left on a limited fragment belong to the attempt and survive whatever the view does. */
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { Provider } from 'react-redux';
import { describe, expect, it } from 'vitest';

import { AttemptItem } from '@/features/attempts/AttemptItem';
import { attemptsApi } from '@/shared/api/endpoints';
import type { AttemptOut, PublicExercise } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { createStore, PERSISTENCE_MIGRATIONS, type AppStore } from './store';

const dictation: PublicExercise = {
  type: 'melodic-dictation',
  prompt: { text: 'Write down the melody', params: {} },
  stimuli: [
    {
      kind: 'audio',
      maxPlays: 3,
      audio: { tempo: 80, timbre: 'piano', events: [], countInBeats: 0, beat: 1 },
    },
  ],
  response: { kind: 'choice', multiple: false, options: [{ id: 'a' }, { id: 'b' }] },
};

const attempt: AttemptOut = {
  id: 'a1',
  kind: 'lesson_test',
  targetId: 'anna/c1/lesson',
  status: 'in_progress',
  feedback: 'on_finish',
  passScore: 0.8,
  score: null,
  passed: null,
  startedAt: '2026-01-01T00:00:00Z',
  finishedAt: null,
  items: [0, 1].map((index) => ({ index, result: null, exercise: dictation })),
};

/** Shows one exercise at a time, like a test the learner moves around in. */
function Sitting() {
  const [index, setIndex] = useState(0);
  return (
    <>
      <button onClick={() => setIndex(0)}>Exercise 1</button>
      <button onClick={() => setIndex(1)}>Exercise 2</button>
      <AttemptItem attempt={attempt} item={attempt.items[index]!} onSubmit={() => undefined} />
    </>
  );
}

function sit(store: AppStore) {
  renderWithMusic(
    <Provider store={store}>
      <Sitting />
    </Provider>,
  );
  return userEvent.setup();
}

describe('listens left', () => {
  it('are not refilled by switching to another exercise and back', async () => {
    const user = sit(createStore(undefined));
    expect(screen.getByText('3 listens left')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Listen/ }));
    await waitFor(() => expect(screen.getByText('2 listens left')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: 'Exercise 2' }));
    // The other exercise has its own count.
    expect(screen.getByText('3 listens left')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Exercise 1' }));
    expect(screen.getByText('2 listens left')).toBeInTheDocument();
  });

  it('are not refilled by reloading the page', () => {
    sit(createStore({ playCounts: { counts: { 'a1:0:0': 2 } } }));
    expect(screen.getByText('1 listen left')).toBeInTheDocument();
  });

  it('stop the fragment from being played once they are used up', () => {
    sit(createStore({ playCounts: { counts: { 'a1:0:0': 3 } } }));
    expect(screen.getByText('0 listens left')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Listen/ })).toBeDisabled();
  });

  it('are forgotten when the attempt is closed', async () => {
    const store = createStore({ playCounts: { counts: { 'a1:0:0': 2, 'a2:0:0': 1 } } });
    await store.dispatch(
      attemptsApi.util.upsertQueryData(
        'getAttempt',
        { id: 'a1', lang: 'en' },
        { ...attempt, status: 'finished', score: 1, passed: true },
      ),
    );
    // Only the closed attempt is dropped; another one still open keeps its counts.
    expect(store.getState().playCounts.counts).toEqual({ 'a2:0:0': 1 });
  });
});

describe('stored state from before listens were kept', () => {
  it('is upgraded instead of discarded', () => {
    const settings = { noteNaming: 'solfege', volume: 0.3, latencyOffsetMs: 120 };
    localStorage.setItem(
      'easymusic:state',
      JSON.stringify({ version: 1, state: { settings, outbox: { items: [], failures: {} } } }),
    );
    const store = createStore();
    // What was saved, and the defaults for what has been added since.
    expect(store.getState().settings).toEqual({ ...settings, termHints: true });
    expect(store.getState().playCounts).toEqual({ counts: {} });
  });

  it('gains an empty set of counts', () => {
    expect(PERSISTENCE_MIGRATIONS[2]!({ settings: {}, outbox: {} })).toEqual({
      settings: {},
      outbox: {},
      playCounts: { counts: {} },
    });
  });
});
