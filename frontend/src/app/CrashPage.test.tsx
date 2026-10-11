/** A part of the interface that fails is replaced by a message and reported, not by a blank page. */
import { render, screen } from '@testing-library/react';
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { errorReporter } from '@/shared/lib/errorReporting';

import { ErrorBoundary, RouteCrash } from './CrashPage';

function Broken(): never {
  throw new Error('the page broke');
}

let report: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  report = vi.spyOn(errorReporter, 'report').mockImplementation(() => undefined);
  // React logs what a boundary catches; that is expected here.
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
});
afterEach(() => vi.restoreAllMocks());

describe('a page that throws', () => {
  function open(path: string) {
    const router = createMemoryRouter(
      [
        {
          element: (
            <div>
              <nav aria-label="Main">the frame</nav>
              <Outlet />
            </div>
          ),
          errorElement: <RouteCrash />,
          children: [
            {
              // As in the application's router: one boundary for every page, inside the frame.
              errorElement: <RouteCrash />,
              children: [
                { path: '/', element: <p>The hub</p> },
                { path: '/broken', element: <Broken /> },
                { path: '/lazy', lazy: () => Promise.reject(new Error('chunk failed to load')) },
              ],
            },
          ],
        },
      ],
      { initialEntries: [path] },
    );
    render(<RouterProvider router={router} />);
  }

  it('is replaced by a message with a way on, inside the frame', async () => {
    open('/broken');
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Something went wrong');
    expect(screen.getByRole('button', { name: 'Reload the page' })).toBeInTheDocument();
    // The navigation is still there: one broken page does not take the others away.
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument();
  });

  it('is reported, with where it happened', async () => {
    open('/broken');
    await screen.findByRole('alert');
    expect(report).toHaveBeenCalledWith(expect.objectContaining({ message: 'the page broke' }), 'route');
  });

  it('is handled the same when its code fails to load', async () => {
    open('/lazy');
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong');
    expect(report).toHaveBeenCalledWith(expect.objectContaining({ message: 'chunk failed to load' }), 'route');
  });

  it('leaves working pages alone', () => {
    open('/');
    expect(screen.getByText('The hub')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(report).not.toHaveBeenCalled();
  });
});

describe('the boundary around the application', () => {
  it('shows its children while they work', () => {
    render(
      <ErrorBoundary>
        <p>All is well</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText('All is well')).toBeInTheDocument();
  });

  it('catches what breaks outside the router, says so in plain words and reports it', () => {
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    );
    // No translations and no kit here: either may be what failed.
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong.');
    expect(screen.getByRole('button', { name: 'Reload' })).toBeInTheDocument();
    expect(report).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ message: 'the page broke' }), 'boundary');
  });

  it('shows a fallback of the caller\'s when given one', () => {
    render(
      <ErrorBoundary fallback={<p>Only this part failed</p>}>
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByText('Only this part failed')).toBeInTheDocument();
  });
});
