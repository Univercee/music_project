/** The seam between the application and the kit: each block is the kit's, under the application's name. */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { Button, linkButton } from './Button';
import { Alert, Badge, Card, PageTitle, ProgressBar, SearchField, Select, Spinner, TextField } from './primitives';

describe('Button', () => {
  it.each([
    ['primary', 'primary'],
    ['secondary', 'ghost'],
    ['ghost', 'text'],
    ['sound', 'secondary'],
  ] as const)('draws %s as the kit\'s %s', (variant, kit) => {
    render(<Button variant={variant}>Go</Button>);
    expect(screen.getByRole('button', { name: 'Go' })).toHaveAttribute('data-variant', kit);
  });

  it('gives a link the very look of the button of the same variant', () => {
    render(
      <>
        <Button>New course</Button>
        <Button variant="secondary">Preview</Button>
        <a href="/new" className={linkButton()}>
          New lesson
        </a>
        <a href="/back" className={linkButton('secondary')}>
          Back
        </a>
      </>,
    );
    expect(screen.getByRole('link', { name: 'New lesson' }).className).toBe(screen.getByRole('button', { name: 'New course' }).className);
    expect(screen.getByRole('link', { name: 'Back' }).className).toBe(screen.getByRole('button', { name: 'Preview' }).className);
  });

  it('is a plain button that passes everything on', async () => {
    const onClick = vi.fn();
    render(
      <Button size="lg" onClick={onClick} aria-describedby="note">
        Start
      </Button>,
    );
    const button = screen.getByRole('button', { name: 'Start' });
    expect(button).toHaveAttribute('type', 'button');
    expect(button).toHaveAttribute('aria-describedby', 'note');
    await userEvent.click(button);
    expect(onClick).toHaveBeenCalledOnce();
  });
});

describe('primitives', () => {
  it('reports progress given as a share', () => {
    const { rerender } = render(<ProgressBar value={0.25} label="Lesson" />);
    const bar = screen.getByRole('progressbar', { name: 'Lesson' });
    expect(bar).toHaveAttribute('aria-valuenow', '25');
    rerender(<ProgressBar value={7} label="Lesson" />);
    expect(bar).toHaveAttribute('aria-valuenow', '100');
  });

  it.each([
    ['ok', 'success'],
    ['bad', 'danger'],
    ['warn', 'warning'],
    ['info', 'info'],
  ] as const)('shows a %s alert in the kit\'s %s tone', (tone, kit) => {
    render(
      <Alert tone={tone} live>
        Message
      </Alert>,
    );
    expect(screen.getByRole('status')).toHaveAttribute('data-tone', kit);
  });

  it('labels a state with a chip', () => {
    render(
      <>
        <Badge tone="bad">Blocked</Badge>
        <Badge>Draft</Badge>
      </>,
    );
    expect(screen.getByText('Blocked')).toHaveAttribute('data-tone', 'danger');
    expect(screen.getByText('Draft')).toHaveAttribute('data-tone', 'locked');
  });

  it('names fields by their labels', () => {
    render(
      <>
        <TextField label="E-mail" hint="We will write here." />
        <SearchField label="Find a course" />
      </>,
    );
    expect(screen.getByLabelText('E-mail')).toHaveAccessibleDescription('We will write here.');
    expect(screen.getByRole('searchbox', { name: 'Find a course' })).toBeInTheDocument();
  });

  it('chooses from a list of the kit\'s own', async () => {
    const onChange = vi.fn();
    render(
      <Select
        label="Mode"
        value="major"
        onChange={onChange}
        options={[
          { value: 'major', label: 'Major' },
          { value: 'minor', label: 'Minor' },
        ]}
      />,
    );
    await userEvent.click(screen.getByRole('combobox', { name: 'Mode' }));
    await userEvent.click(screen.getByRole('option', { name: 'Minor' }));
    expect(onChange).toHaveBeenCalledExactlyOnceWith('minor');
  });

  it('has a card, a spinner and a page title', () => {
    render(
      <>
        <PageTitle subtitle="Everything published">Hub</PageTitle>
        <Card data-testid="card">Inside</Card>
        <Spinner label="Loading" />
      </>,
    );
    expect(screen.getByRole('heading', { level: 1, name: 'Hub' })).toBeInTheDocument();
    expect(screen.getByText('Everything published')).toBeInTheDocument();
    expect(screen.getByTestId('card')).toHaveAttribute('data-tone', 'surface');
    expect(screen.getByRole('status')).toHaveTextContent('Loading');
  });
});
