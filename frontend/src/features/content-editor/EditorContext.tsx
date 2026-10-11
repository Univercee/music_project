import { createContext, useContext, type ReactNode } from 'react';

import type { EditorTemplates, ExerciseTypes, PreviewIn, PreviewOut } from '@/shared/api/types';

/** What asking for a preview comes back with: the exercises, or why there are none. */
export type PreviewResult = { data: PreviewOut } | { problems: string[] };

/** What every form in the editor needs to know about the course it is editing. */
export interface EditorEnv {
  /** Languages of the course, in its order. Every text has one field per language. */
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

export function EditorEnvProvider({ value, children }: { value: EditorEnv; children: ReactNode }) {
  return <EnvContext value={value}>{children}</EnvContext>;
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
