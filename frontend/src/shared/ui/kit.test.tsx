/** The UI kit is a package of this workspace: the application can import it. */
import { Button, DEVICES } from '@fml/ui';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

describe('@fml/ui', () => {
  it('resolves from the application, types and all', () => {
    render(<Button icon="play-circle">Start</Button>);
    expect(screen.getByRole('button', { name: 'Start' })).toHaveAttribute('data-variant', 'primary');
    expect(DEVICES).toEqual(['desktop', 'tablet', 'mobile']);
  });
});
