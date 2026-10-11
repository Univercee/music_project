import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { Tooltip } from './Tooltip';

function show() {
  render(
    <p>
      <button>before</button>
      <Tooltip content={<a href="/more">Read more</a>}>a word</Tooltip>
      <button>after</button>
    </p>,
  );
  return userEvent.setup();
}

describe('a hint', () => {
  it('is absent until asked for', () => {
    show();
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    expect(screen.getByText('a word')).not.toHaveAttribute('aria-describedby');
  });

  it('appears on hover and goes when the pointer leaves', async () => {
    const user = show();
    await user.hover(screen.getByText('a word'));
    expect(screen.getByRole('tooltip')).toHaveTextContent('Read more');
    await user.unhover(screen.getByText('a word'));
    // It lingers for a moment, then goes.
    expect(screen.getByRole('tooltip')).toBeVisible();
    await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument());
  });

  it('stays while the pointer is on the hint itself, so that its link can be used', async () => {
    const user = show();
    await user.hover(screen.getByText('a word'));
    await user.hover(screen.getByRole('link', { name: 'Read more' }));
    await new Promise((resolve) => setTimeout(resolve, 250));
    expect(screen.getByRole('tooltip')).toBeVisible();
  });

  it('is reached with the keyboard and described to a screen reader', async () => {
    const user = show();
    await user.tab(); // the button before
    await user.tab(); // the word
    const word = screen.getByText('a word');
    expect(word).toHaveFocus();
    const hint = screen.getByRole('tooltip');
    expect(word).toHaveAttribute('aria-describedby', hint.id);
  });

  it('keeps open while focus is on its link and closes when focus moves on', async () => {
    const user = show();
    await user.tab();
    await user.tab();
    await user.tab();
    expect(screen.getByRole('link', { name: 'Read more' })).toHaveFocus();
    expect(screen.getByRole('tooltip')).toBeVisible();
    await user.tab();
    expect(screen.getByRole('button', { name: 'after' })).toHaveFocus();
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('closes on Escape', async () => {
    const user = show();
    await user.tab();
    await user.tab();
    expect(screen.getByRole('tooltip')).toBeVisible();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('opens on a tap and closes on a tap elsewhere', async () => {
    const user = show();
    await user.click(screen.getByText('a word'));
    expect(screen.getByRole('tooltip')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'before' }));
    await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument());
  });
});
