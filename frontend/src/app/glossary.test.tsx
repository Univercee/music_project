/** Notes, signs and terms marked in texts, the hints over them, and the glossary page. */
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactElement } from 'react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { describe, expect, it } from 'vitest';

import { BlockView } from '@/content-blocks/BlockView';
import { ExerciseView } from '@/exercises/ExerciseView';
import { MusicI18nProvider } from '@/music/i18n/MusicI18n';
import { RichMarkdown } from '@/music/text/RichMarkdown';
import { RichText } from '@/music/text/RichText';
import { GlossaryLink } from '@/pages/GlossaryLink';
import { GlossaryPage } from '@/pages/GlossaryPage';
import type { Glossary, PublicExercise } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import english from '../../../content/glossary/en.json';
import russian from '../../../content/glossary/ru.json';

const link = (termKey: string) => <GlossaryLink termKey={termKey} />;

/** As in the app: with a glossary, and with hints that lead to the glossary page. */
function show(ui: ReactElement, glossary: Glossary = english as Glossary, at = '/', termMarks = true) {
  const router = createMemoryRouter(
    [
      { path: '/', element: ui },
      { path: '/glossary', element: <GlossaryPage /> },
    ],
    { initialEntries: [at] },
  );
  render(
    <MusicI18nProvider glossary={glossary} naming={null} termLink={link} termMarks={termMarks}>
      <RouterProvider router={router} />
    </MusicI18nProvider>,
  );
  return { router, user: userEvent.setup() };
}

const marked = (key: string) =>
  [...document.querySelectorAll(`[data-term="${key}"]`)].map((node) => node.textContent);

describe('a line of text', () => {
  it('sets notes, signs and terms apart', () => {
    show(<RichText text="{{note:G4}} sits on the staff; F♯ is a sharp." />);
    expect(screen.getByText('G4')).toHaveClass('music-note');
    expect(screen.getByText('staff')).toHaveClass('music-term');
    // A sign and the word for it are the same term, marked as a sign.
    expect(marked('term:sharp')).toEqual(['♯', 'sharp']);
    expect(screen.getByText('♯')).toHaveClass('music-sign');
    expect(document.body).toHaveTextContent('G4 sits on the staff; F♯ is a sharp.');
  });

  it('explains nothing unless asked to', async () => {
    const { user } = show(<RichText text="The staff." />);
    await user.hover(screen.getByText('staff'));
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    expect(screen.getByText('staff')).not.toHaveAttribute('tabindex');
  });

  it('explains a term on hover, with the way to the glossary', async () => {
    const { user, router } = show(<RichText text="Add a ♭ here." hints />);
    await user.hover(screen.getByText('♭'));
    const hint = within(screen.getByRole('tooltip'));
    expect(hint.getByText('flat')).toBeVisible();
    expect(hint.getByText(/lowers a note by one semitone/)).toBeVisible();
    await user.click(hint.getByRole('link', { name: /Open in the glossary/ }));
    expect(router.state.location.pathname + router.state.location.hash).toBe(
      '/glossary#term-flat',
    );
  });

  it('explains a term to the keyboard as well', async () => {
    const { user } = show(<RichText text="A {{interval:P5}}." hints />);
    await user.tab();
    expect(screen.getByRole('tooltip')).toHaveTextContent(/perfect fifth.*Seven semitones/);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('inside a link explains a term to the pointer only, and offers no link of its own', async () => {
    const { user } = show(
      <a href="/lesson">
        <RichText text="Notes on the staff" hints="hover" />
      </a>,
    );
    const term = screen.getByText('staff');
    // The link is what takes the focus; the word inside it does not.
    expect(term).not.toHaveAttribute('tabindex');
    await user.hover(term);
    const hint = within(screen.getByRole('tooltip'));
    expect(hint.getByText(/Five parallel lines/)).toBeVisible();
    expect(hint.queryByRole('link')).not.toBeInTheDocument();
    expect(term).toHaveAttribute('aria-describedby', screen.getByRole('tooltip').id);
  });

  it('leaves terms as plain words when the learner has turned the marks off', async () => {
    const { user } = show(<RichText text="{{note:G4}} sits on the staff; F♯ is a sharp." hints />, english as Glossary, '/', false);
    expect(document.body).toHaveTextContent('G4 sits on the staff; F♯ is a sharp.');
    expect(marked('term:staff')).toEqual([]);
    expect(marked('term:sharp')).toEqual([]);
    expect(document.querySelector('.music-term, .music-sign')).toBeNull();
    await user.hover(screen.getByText(/sits on the staff/));
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    // Notes are not terms: they stay set apart.
    expect(screen.getByText('G4')).toHaveClass('music-note');
  });

  // The Russian glossary has by far the most word forms to match: building its matcher
  // takes a couple of seconds here, and more when the whole suite runs at once.
  it('follows the language of the glossary', { timeout: 20_000 }, () => {
    show(<RichText text="От {{note:C4}} до малой терции" />, russian as Glossary);
    expect(screen.getByText('до первой октавы')).toHaveClass('music-note');
    expect(marked('interval:m3')).toEqual(['малой терции']);
  });
});

describe('with the marks turned off', () => {
  it('shows theory and questions without a single marked term', () => {
    show(<RichMarkdown text="A **sharp** raises a note; see the staff." />, english as Glossary, '/', false);
    expect(document.querySelector('[data-term]')).toBeNull();
    expect(document.body).toHaveTextContent('A sharp raises a note; see the staff.');
  });
});

describe('theory written in Markdown', () => {
  it('marks terms inside its formatting and explains them', async () => {
    const { user } = show(
      <RichMarkdown text={'A **clef** at the start of the staff.\n\n- {{note:C4}}\n- a tie'} />,
    );
    expect(screen.getByText('clef').closest('strong')).not.toBeNull();
    expect(screen.getByText('C4')).toHaveClass('music-note');
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
    await user.hover(screen.getByText('tie'));
    expect(screen.getByRole('tooltip')).toHaveTextContent(/curved line/);
  });

  it('leaves code alone and does not explain inside a link', async () => {
    const { user } = show(
      <RichMarkdown text={'Type `sharp` or read [about the sharp](https://example.com).'} />,
    );
    expect(screen.getByText('sharp', { selector: 'code' })).toBeVisible();
    // Marked, but pressing a link must do one thing only.
    expect(marked('term:sharp')).toEqual(['sharp']);
    const inLink = within(screen.getByRole('link')).getByText('sharp');
    await user.hover(inLink);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('renders no raw HTML', () => {
    show(<RichMarkdown text={'<img src=x onerror=alert(1)> a note'} />);
    expect(document.querySelector('img')).toBeNull();
  });

  it('is what a theory block and its caption are made of', async () => {
    const { user } = show(
      <>
        <BlockView block={{ type: 'markdown', text: 'The tempo is steady.' }} />
        <BlockView block={{ type: 'callout', variant: 'tip', text: 'Mind the {{term:rest}}.' }} />
      </>,
    );
    await user.hover(screen.getByText('tempo'));
    expect(screen.getByRole('tooltip')).toHaveTextContent(/beats per minute/);
    expect(marked('term:rest')).toEqual(['rest (silence)']);
  });
});

describe('a question', () => {
  const exercise: PublicExercise = {
    type: 'theory-choice',
    prompt: { text: 'Which sign is the flat? {{note:B4}}', params: {} },
    stimuli: [],
    response: {
      kind: 'choice',
      multiple: false,
      options: [
        { id: 'a', music: 'interval:m3' },
        { id: 'b', text: 'the natural sign' },
      ],
    },
  };

  it('marks its terms but never explains them: a hint would give the answer away', async () => {
    const user = userEvent.setup();
    renderWithMusic(
      <ExerciseView
        exercise={exercise}
        result={null}
        feedback="on_finish"
        sending={false}
        waiting={false}
        error={null}
        onSubmit={() => undefined}
      />,
    );
    expect(screen.getByRole('heading')).toHaveTextContent('Which sign is the flat? B4');
    expect(marked('term:flat')).toEqual(['flat']);
    expect(marked('interval:m3')).toEqual(['minor third']);
    expect(marked('term:natural')).toEqual(['natural sign']);
    for (const term of document.querySelectorAll('[data-term]')) {
      await user.hover(term);
      expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    }
    // The options are still what they were: one press chooses one.
    await user.click(screen.getByRole('radio', { name: /minor third/ }));
    expect(screen.getByRole('radio', { name: /minor third/ })).toBeChecked();
  });
});

describe('the glossary page', () => {
  it('lists every term under its section, with its definition', () => {
    show(<GlossaryPage />);
    const signs = within(screen.getByRole('region', { name: 'Accidentals' }));
    expect(signs.getAllByRole('term').map((term) => term.textContent)).toEqual([
      'accidental',
      'sharp♯',
      'flat♭',
      'natural sign♮',
      'double sharp𝄪',
      'double flat𝄫',
    ]);
    expect(signs.getByText(/raises a note by one semitone/)).toBeVisible();
    for (const name of ['Notation', 'Rhythm and time', 'Intervals', 'Chord kinds', 'Note values']) {
      expect(screen.getByRole('region', { name })).toBeVisible();
    }
    expect(screen.getAllByRole('term')).toHaveLength(
      Object.keys(english.terms).length + Object.keys(english.intervals).length + 9 + 8 + 5,
    );
  });

  it('is searched by name, by form and by what a definition says', async () => {
    const { user } = show(<GlossaryPage />);
    const search = screen.getByRole('searchbox', { name: 'Search the glossary' });
    await user.type(search, 'staves');
    expect(screen.getAllByRole('term').map((term) => term.textContent)).toEqual(['staff']);
    await user.clear(search);
    await user.type(search, 'tritone');
    expect(screen.getAllByRole('term').map((term) => term.textContent)).toEqual([
      'augmented fourthA4',
    ]);
    await user.clear(search);
    await user.type(search, 'zzz');
    expect(screen.getByText('No term matches.')).toBeVisible();
    expect(screen.queryByRole('term')).not.toBeInTheDocument();
  });

  it('points out the term a hint led to', () => {
    show(<p>home</p>, english as Glossary, '/glossary#interval-m3');
    const entry = document.getElementById('interval-m3')!;
    expect(entry).toHaveTextContent('minor third');
    expect(entry).toHaveClass('border-brand');
    expect(document.getElementById('interval-M3')).not.toHaveClass('border-brand');
  });

  it('speaks the language of the glossary', () => {
    show(<GlossaryPage />, russian as Glossary);
    expect(screen.getByText('скрипичный ключ')).toBeVisible();
    expect(screen.getByText(/Знак ♯ повышает ноту на полутон/)).toBeVisible();
  });

  it('says so when the installation has no terms yet', () => {
    render(
      <MusicI18nProvider glossary={undefined} naming={null}>
        <RouterProvider router={createMemoryRouter([{ path: '/', element: <GlossaryPage /> }])} />
      </MusicI18nProvider>,
    );
    expect(screen.getByText('The glossary has no terms yet.')).toBeVisible();
  });
});
