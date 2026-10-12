/** What the pages of the studio have in common: links, a loading state, the editor's tools. */
import { useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';

import { type EditorEnv, type PreviewResult } from '@/features/content-editor/EditorContext';
import { useGetExerciseTypesQuery, usePreviewItemMutation } from '@/shared/api/endpoints';
import type { SaveOut } from '@/shared/api/types';
import { linkButton } from '@/shared/ui/Button';
import { Alert, Spinner } from '@/shared/ui/primitives';

export const previewLink = linkButton('secondary');
export const primaryLink = linkButton('primary');

export function Loading({ failed }: { failed: boolean }) {
  const { t } = useTranslation('common');
  return failed ? (
    <Alert tone="bad">{t('errors.loadFailed')}</Alert>
  ) : (
    <Spinner label={t('loading')} />
  );
}

export function BackToStudio() {
  const { t } = useTranslation('admin');
  return (
    <Link to="/studio" className="mb-4 inline-block text-sm text-brand hover:underline">
      {t('tree.back')}
    </Link>
  );
}

type PreviewIn = Parameters<NonNullable<EditorEnv['preview']>>[0];

/**
 * What the forms of an exercise need from the API, whichever page they are on: the
 * schemas of the exercise types, and a way to ask how an item looks to a learner.
 */
export function useExerciseTools(): Pick<EditorEnv, 'exerciseTypes' | 'preview'> {
  const types = useGetExerciseTypesQuery();
  const [request] = usePreviewItemMutation();
  return useMemo(
    () => ({
      exerciseTypes: types.data,
      preview: async (body: PreviewIn): Promise<PreviewResult> => {
        const outcome = await request(body);
        if (!('error' in outcome)) return { data: outcome.data };
        const failure = (outcome.error as { data?: { error?: { message?: string; details?: unknown } } })
          .data?.error;
        const problems = (failure?.details as { problems?: { where: string; message: string }[] })
          ?.problems;
        return {
          problems: problems?.map((problem) => `${problem.where}: ${problem.message}`) ?? [
            failure?.message ?? '',
          ],
        };
      },
    }),
    [types.data, request],
  );
}

/** What the page that created a document hands to the page that goes on editing it. */
export interface Handover {
  saved?: SaveOut;
}

/**
 * The outcome of the save that created the document being opened, if it was just
 * created: the page that made the save has been left, so this one reports it.
 */
export function useCreationReport(ready: boolean): SaveOut | undefined {
  const location = useLocation();
  const navigate = useNavigate();
  const saved = (location.state as Handover | null)?.saved;
  // Once the editor has taken it, drop it from history: a reload should not repeat it.
  useEffect(() => {
    if (ready && saved) void navigate(location.pathname, { replace: true, state: null });
  }, [ready, saved, navigate, location.pathname]);
  return saved;
}
