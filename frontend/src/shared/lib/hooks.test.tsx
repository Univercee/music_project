import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { useHeld, useStoredState } from './hooks';

function Notice({ active }: { active: boolean }) {
  return useHeld(active, 2000) ? <p>Still waiting</p> : null;
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));

describe('a notice about a state that lasts', () => {
  it('says nothing while the state is brief', () => {
    const { rerender } = render(<Notice active={false} />);
    rerender(<Notice active />);
    pass(300);
    rerender(<Notice active={false} />);
    pass(5000);
    expect(screen.queryByText('Still waiting')).not.toBeInTheDocument();
  });

  it('speaks once the state has lasted, and stops as soon as it ends', () => {
    const { rerender } = render(<Notice active />);
    pass(1999);
    expect(screen.queryByText('Still waiting')).not.toBeInTheDocument();
    pass(1);
    expect(screen.getByText('Still waiting')).toBeInTheDocument();
    rerender(<Notice active={false} />);
    expect(screen.queryByText('Still waiting')).not.toBeInTheDocument();
  });

  it('starts counting again after a break: brief states do not add up', () => {
    const { rerender } = render(<Notice active />);
    pass(1500);
    rerender(<Notice active={false} />);
    rerender(<Notice active />);
    pass(1500);
    expect(screen.queryByText('Still waiting')).not.toBeInTheDocument();
    pass(500);
    expect(screen.getByText('Still waiting')).toBeInTheDocument();
  });
});

const isWord = (value: unknown): value is string => typeof value === 'string';

function Word({ storageKey }: { storageKey: string }) {
  const [word, setWord] = useStoredState(storageKey, 'none', isWord);
  return (
    <button type="button" onClick={() => setWord('kept')}>
      {word}
    </button>
  );
}

describe('state remembered by the browser', () => {
  beforeEach(() => {
    vi.useRealTimers();
    localStorage.clear();
  });

  it('starts from the fallback, and what is set is there on the next visit', () => {
    const first = render(<Word storageKey="word" />);
    expect(screen.getByRole('button')).toHaveTextContent('none');
    act(() => screen.getByRole('button').click());
    expect(screen.getByRole('button')).toHaveTextContent('kept');
    first.unmount();
    render(<Word storageKey="word" />);
    expect(screen.getByRole('button')).toHaveTextContent('kept');
  });

  it('ignores what it does not recognise, and reads another key when given one', () => {
    localStorage.setItem('word', '42');
    localStorage.setItem('other', JSON.stringify('elsewhere'));
    const { rerender } = render(<Word storageKey="word" />);
    expect(screen.getByRole('button')).toHaveTextContent('none');
    rerender(<Word storageKey="other" />);
    expect(screen.getByRole('button')).toHaveTextContent('elsewhere');
  });

  it('still works when the browser refuses to store anything', () => {
    const refuse = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('QuotaExceededError');
    });
    render(<Word storageKey="word" />);
    act(() => screen.getByRole('button').click());
    expect(screen.getByRole('button')).toHaveTextContent('kept');
    refuse.mockRestore();
  });
});
