/**
 * Text of the course with its notes, signs and terms set apart.
 *
 * `RichText` is for a single line (a title, a caption, a question); `RichMarkdown`
 * (in its own file, so that only pages with theory load the Markdown renderer) for
 * theory written in Markdown. Both mark the same things the same way; whether a
 * term also explains itself on hover is the caller's choice:
 *
 * - in theory and help, yes (`hints`): that is where one learns the word;
 * - in a question or an answer option, no: the hint would give the answer away;
 * - inside a link or a button, no: it already does something when pressed.
 */
import { useMemo, type ReactNode } from 'react';

import { cn } from '@/shared/lib/cn';
import { Tooltip } from '@/shared/ui/Tooltip';

import { useMusicFormatter, useTermLink } from '../i18n/MusicI18n';
import type { Segment, TermRef } from './segments';

/** What a hint over a term says: the term, its sign or abbreviation, what it means. */
export function TermCard({ term }: { term: TermRef }) {
  const link = useTermLink();
  return (
    <span className="block space-y-1">
      <span className="block font-semibold">
        {term.name}
        {term.short && term.short !== term.name ? (
          <span className="ml-2 font-normal text-muted">{term.short}</span>
        ) : null}
      </span>
      <span className="block">{term.definition}</span>
      {link?.(term.key)}
    </span>
  );
}

interface TermMarkProps {
  term: TermRef;
  hints: boolean;
  children: ReactNode;
}

/** A term of the glossary as it stands in a text. */
export function TermMark({ term, hints, children }: TermMarkProps) {
  const sign = term.category === 'accidentals';
  const className = cn(sign ? 'music-sign' : 'music-term', hints && 'cursor-help');
  if (!hints || !term.definition) {
    return (
      <span className={className} data-term={term.key}>
        {children}
      </span>
    );
  }
  return (
    <Tooltip content={<TermCard term={term} />} className={className} data-term={term.key}>
      {children}
    </Tooltip>
  );
}

export function NoteMark({ children }: { children: ReactNode }) {
  return <span className="music-note">{children}</span>;
}

function SegmentView({ segment, hints }: { segment: Segment; hints: boolean }) {
  if (segment.kind === 'note') return <NoteMark>{segment.text}</NoteMark>;
  if (segment.kind === 'term') {
    return (
      <TermMark term={segment.term} hints={hints}>
        {segment.text}
      </TermMark>
    );
  }
  return <>{segment.text}</>;
}

interface RichTextProps {
  text: string;
  /** Explain terms on hover and focus. Off by default: see the note above. */
  hints?: boolean;
}

/** One line of text with its music tokens rendered and its terms marked. */
export function RichText({ text, hints = false }: RichTextProps) {
  const formatter = useMusicFormatter();
  const segments = useMemo(() => formatter.segments(text), [formatter, text]);
  return (
    <>
      {segments.map((segment, index) => (
        <SegmentView key={index} segment={segment} hints={hints} />
      ))}
    </>
  );
}
