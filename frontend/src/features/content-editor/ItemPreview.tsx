import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ExerciseView } from '@/exercises/ExerciseView';
import type { ItemResult, PreviewOut } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert } from '@/shared/ui/primitives';

import { useEditorEnv } from './EditorContext';

type Json = Record<string, unknown>;
type Shown = PreviewOut['items'][number];

/** One previewed exercise: tried like a learner would, or shown with its answer. */
function Sample({ shown, number, total }: { shown: Shown; number: number; total: number }) {
  const { t } = useTranslation('admin');
  const [answered, setAnswered] = useState(false);
  const result: ItemResult | null = answered
    ? {
        answer: shown.solution,
        tries: 1,
        revealed: true,
        score: 1,
        correct: true,
        solution: shown.solution,
        details: null,
      }
    : null;
  return (
    <li className="rounded-xl border border-line bg-canvas p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold text-muted">
          {total > 1 ? t('preview.sample', { number, total }) : t('preview.asLearner')}
        </span>
        <Button variant="ghost" size="sm" onClick={() => setAnswered(!answered)}>
          {t(answered ? 'preview.hideAnswer' : 'preview.showAnswer')}
        </Button>
      </div>
      <ExerciseView
        // The answer shown or hidden is another state of the widgets: start them afresh.
        key={String(answered)}
        exercise={shown.exercise}
        result={result}
        feedback="immediate"
        sending={false}
        waiting={false}
        error={null}
        // Nothing is graded here: answering shows what the right answer is.
        onSubmit={() => setAnswered(true)}
      />
    </li>
  );
}

/**
 * Shows an item of the draft as a learner would get it, without saving anything.
 * A generator shows a few of the exercises it deals; "Other examples" deals again.
 */
export function ItemPreview({ item }: { item: Json }) {
  const { t } = useTranslation('admin');
  const { preview, locales, defaultLocale } = useEditorEnv();
  const [locale, setLocale] = useState(defaultLocale);
  const [seed, setSeed] = useState(0);
  const [state, setState] = useState<
    | { status: 'idle' | 'loading' }
    | { status: 'shown'; data: PreviewOut; seed: number }
    | { status: 'failed'; problems: string[] }
  >({ status: 'idle' });
  if (!preview) return null;

  const run = async (nextSeed: number, nextLocale = locale) => {
    setState({ status: 'loading' });
    setSeed(nextSeed);
    const outcome = await preview({ item, locale: nextLocale, defaultLocale, seed: nextSeed });
    if ('data' in outcome) setState({ status: 'shown', data: outcome.data, seed: nextSeed });
    else setState({ status: 'failed', problems: outcome.problems });
  };

  return (
    <div className="space-y-3 rounded-xl border border-dashed border-line p-3">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="secondary"
          size="sm"
          disabled={state.status === 'loading'}
          onClick={() => void run(seed)}
        >
          {t(state.status === 'shown' ? 'preview.refresh' : 'preview.show')}
        </Button>
        {'generator' in item && state.status === 'shown' ? (
          <Button variant="ghost" size="sm" onClick={() => void run(seed + 1)}>
            {t('preview.other')}
          </Button>
        ) : null}
        {locales.length > 1 ? (
          <label className="flex items-center gap-2 text-sm">
            <span className="text-muted">{t('preview.language')}</span>
            <select
              value={locale}
              onChange={(event) => {
                setLocale(event.target.value);
                if (state.status === 'shown') void run(seed, event.target.value);
              }}
              className="h-8 rounded-lg border border-line bg-surface px-2 text-sm"
            >
              {locales.map((code) => (
                <option key={code} value={code}>
                  {code.toUpperCase()}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {state.status === 'shown' ? (
          <Button variant="ghost" size="sm" onClick={() => setState({ status: 'idle' })}>
            {t('preview.close')}
          </Button>
        ) : null}
      </div>

      {state.status === 'failed' ? (
        <Alert tone="bad" live title={t('preview.failed')}>
          <ul className="list-disc pl-5">
            {state.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </Alert>
      ) : null}
      {state.status === 'shown' ? (
        <ol aria-label={t('preview.title')} className="space-y-3">
          {state.data.items.map((shown, index) => (
            <Sample
              key={`${state.seed}:${index}`}
              shown={shown}
              number={index + 1}
              total={state.data.items.length}
            />
          ))}
        </ol>
      ) : null}
    </div>
  );
}
