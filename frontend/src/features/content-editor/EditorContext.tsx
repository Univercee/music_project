import { createContext, useContext, type ReactNode } from 'react';

import type { EditorTemplates } from '@/shared/api/types';

/** What every form in the editor needs to know about the course it is editing. */
export interface EditorEnv {
  /** Languages of the course, in its order. Every text has one field per language. */
  locales: string[];
  /** The language learners fall back to; a text must at least exist in it. */
  defaultLocale: string;
  /** Valid starting points for whatever the author adds. They come from the server. */
  templates: EditorTemplates;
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
