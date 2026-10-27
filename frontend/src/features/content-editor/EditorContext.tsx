import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';

import { useStoredState } from '@/shared/lib/hooks';

import type { EditorTemplates, ExerciseTypes, PreviewIn, PreviewOut } from '@/shared/api/types';

/** What asking for a preview comes back with: the exercises, or why there are none. */
export type PreviewResult = { data: PreviewOut } | { problems: string[] };

/** What every form in the editor needs to know about the course it is editing. */
export interface EditorEnv {
  /** Languages of the course, in its order. Every text is written in each of them. */
  locales: string[];
  /** The language learners fall back to; a text must at least exist in it. */
  defaultLocale: string;
  /** Valid starting points for whatever the author adds. They come from the server. */
  templates: EditorTemplates;
  /**
   * The schema of every exercise type. With it an exercise is edited in a form;
   * without it (not loaded, or a type it lacks) as JSON, which always works.
   */
  exerciseTypes?: ExerciseTypes | undefined;
  /** Asks the server how an item would look to a learner. Absent: no preview offered. */
  preview?: ((request: PreviewIn) => Promise<PreviewResult>) | undefined;
}

const EnvContext = createContext<EditorEnv | null>(null);

/**
 * Which language the author is writing in. Texts are edited one language at a
 * time: a field per language for every text made the forms several times longer.
 * `compare` brings all languages back side by side, for translating.
 */
export interface EditLanguage {
  locale: string;
  setLocale: (locale: string) => void;
  compare: boolean;
  setCompare: (compare: boolean) => void;
}

const LanguageContext = createContext<EditLanguage | null>(null);

const isText = (value: unknown): value is string => typeof value === 'string';

export function EditorEnvProvider({
  value,
  children,
}: {
  value: EditorEnv;
  children: ReactNode;
}) {
  // One choice for the whole studio: an author usually writes in one language.
  const [stored, setLocale] = useStoredState('studio.editLanguage', value.defaultLocale, isText);
  const [compare, setCompare] = useState(false);
  const locale = value.locales.includes(stored) ? stored : value.defaultLocale;
  const language = useMemo(
    () => ({ locale, setLocale, compare, setCompare }),
    [locale, setLocale, compare],
  );
  return (
    <EnvContext value={value}>
      <LanguageContext value={language}>{children}</LanguageContext>
    </EnvContext>
  );
}

/** The language being written in. Outside an editor: none. */
export function useEditLanguage(): EditLanguage | null {
  return useContext(LanguageContext);
}

/** The environment, if there is one: for parts that also appear outside the editor. */
export function useOptionalEditorEnv(): EditorEnv | null {
  return useContext(EnvContext);
}

export function useEditorEnv(): EditorEnv {
  const env = useContext(EnvContext);
  if (!env) throw new Error('the content editor forms must be rendered inside EditorEnvProvider');
  return env;
}

/**
 * Lets a JSON field tell the editor frame that it currently holds text that does
 * not parse, so that saving is held back until it is fixed.
 */
export type ReportValidity = (fieldId: string, valid: boolean) => void;

const ValidityContext = createContext<ReportValidity>(() => undefined);

export const ValidityProvider = ValidityContext;

export function useReportValidity(): ReportValidity {
  return useContext(ValidityContext);
}
