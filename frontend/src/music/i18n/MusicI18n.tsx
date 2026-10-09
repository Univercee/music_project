import { createContext, useContext, useMemo, type ReactNode } from 'react';

import type { Glossary } from '@/shared/api/types';

import { createMusicFormatter, type MusicFormatter, type NoteNaming } from './format';

const FormatterContext = createContext<MusicFormatter>(createMusicFormatter(undefined, null));

interface MusicI18nProviderProps {
  glossary: Glossary | undefined;
  /** The learner's preferred naming system; null follows the language's default. */
  naming: NoteNaming | null;
  children: ReactNode;
}

/**
 * Supplies the term formatter to everything below. The glossary and the naming
 * preference are passed in by the app layer, so this module depends on neither
 * the API client nor the settings store.
 */
export function MusicI18nProvider({ glossary, naming, children }: MusicI18nProviderProps) {
  const formatter = useMemo(() => createMusicFormatter(glossary, naming), [glossary, naming]);
  return <FormatterContext value={formatter}>{children}</FormatterContext>;
}

export function useMusicFormatter(): MusicFormatter {
  return useContext(FormatterContext);
}

/** Plain text with its music tokens rendered. */
export function MusicText({ text }: { text: string }) {
  return <>{useMusicFormatter().text(text)}</>;
}
