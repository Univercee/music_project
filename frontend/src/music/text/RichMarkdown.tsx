import { useMemo, type ReactNode } from 'react';
import Markdown, { type Components, type Options } from 'react-markdown';

import { useMusicFormatter } from '../i18n/MusicI18n';
import { remarkMusicText } from './remarkMusicText';
import { NoteMark, TermMark } from './RichText';

interface RichMarkdownProps {
  text: string;
  /** Explain terms on hover and focus. Theory does; see RichText.tsx. */
  hints?: boolean;
}

type MarkProps = { children?: ReactNode; 'data-term'?: string; 'data-plain'?: string };

/**
 * Markdown with the same marking. Rendered without raw HTML, so content cannot
 * inject markup.
 */
export function RichMarkdown({ text, hints = true }: RichMarkdownProps) {
  const formatter = useMusicFormatter();
  const plugins = useMemo<Options['remarkPlugins']>(
    () => [[remarkMusicText, formatter.segments]],
    [formatter],
  );
  const components = useMemo(
    () =>
      ({
        'music-note': ({ children }: MarkProps) => <NoteMark>{children}</NoteMark>,
        'music-term': ({ children, ...props }: MarkProps) => {
          const term = formatter.term(props['data-term'] ?? '');
          if (!term) return <>{children}</>;
          return (
            <TermMark term={term} hints={hints && !props['data-plain']}>
              {children}
            </TermMark>
          );
        },
      }) as Components,
    [formatter, hints],
  );
  return (
    <Markdown remarkPlugins={plugins} components={components}>
      {text}
    </Markdown>
  );
}
