import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { useHeld } from './hooks';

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
