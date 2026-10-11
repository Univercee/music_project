import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { AudioSpec } from '@/shared/api/types';
import { createFakeEngine, renderWithMusic } from '@/test/harness';

import { PlayButton } from './PlayButton';

const audio = (countInBeats: number): AudioSpec => ({
  tempo: 60,
  timbre: 'click',
  events: [],
  countInBeats,
  beat: 1,
});

describe('PlayButton', () => {
  it('says that the clicks before the fragment are the metronome', () => {
    renderWithMusic(<PlayButton audio={audio(4)} />);
    expect(screen.getByTestId('count-in-notice')).toHaveTextContent(
      'The first 4 clicks are the metronome: they are not part of what you are asked to listen to.',
    );
  });

  it('uses the singular for a single click', () => {
    renderWithMusic(<PlayButton audio={audio(1)} />);
    expect(screen.getByTestId('count-in-notice')).toHaveTextContent(
      'The first click is the metronome',
    );
  });

  it('says nothing about a metronome when there is no count-in', () => {
    renderWithMusic(<PlayButton audio={audio(0)} />);
    expect(screen.queryByTestId('count-in-notice')).not.toBeInTheDocument();
  });

  it('counts its own plays when nobody else does', async () => {
    const fake = createFakeEngine();
    renderWithMusic(<PlayButton audio={audio(0)} maxPlays={2} />, { engine: fake.engine });
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /Listen/ }));
    await waitFor(() => expect(screen.getByText('1 listen left')).toBeInTheDocument());
    expect(fake.engine.play).toHaveBeenCalledTimes(1);
  });

  it('shows the count it is given and reports each play', async () => {
    const onPlayed = vi.fn();
    renderWithMusic(<PlayButton audio={audio(0)} maxPlays={3} plays={2} onPlayed={onPlayed} />);
    expect(screen.getByText('1 listen left')).toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole('button', { name: /Listen/ }));
    await waitFor(() => expect(onPlayed).toHaveBeenCalledTimes(1));
    // The owner decides what the count is now; the button does not add its own on top.
    expect(screen.getByText('1 listen left')).toBeInTheDocument();
  });

  it('cannot be started once the given count reaches the limit', () => {
    renderWithMusic(<PlayButton audio={audio(0)} maxPlays={3} plays={3} />);
    expect(screen.getByRole('button', { name: /Listen/ })).toBeDisabled();
  });
});
