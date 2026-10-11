import { useState, type ComponentType } from 'react';
import { useTranslation } from 'react-i18next';

import { RichText } from '@/music/text/RichText';
import type { Answer, ItemResult, PublicExercise, ResponseSpec, Stimulus } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert } from '@/shared/ui/primitives';

import { RESPONSES, STIMULI } from './registry';
import { revealed, type ResponseProps, type StimulusProps } from './types';

export interface ExerciseViewProps {
  exercise: PublicExercise;
  /** The saved answer and, once revealed, its grade. */
  result: ItemResult | null;
  /** immediate: the answer is marked at once; on_finish: marks come after the whole test. */
  feedback: 'immediate' | 'on_finish';
  /** An answer is on its way to the server. */
  sending: boolean;
  /** The answer is queued until the connection returns. */
  waiting: boolean;
  /** Why the last submission was refused, already localized. */
  error?: string | null;
  /** Review only: the attempt is closed. */
  readOnly?: boolean;
  onSubmit: (answer: Answer) => void;
}

const MUSIC_TOKEN = /^[a-z]+:/;

/**
 * The question text: custom wording from content, or the default for the exercise
 * type. Music tokens are left in it for `RichText`, which names and marks them.
 */
function usePrompt(exercise: PublicExercise): string {
  const { t } = useTranslation('exercises');
  const { text, params = {} } = exercise.prompt;
  if (text) return text;
  const values = Object.fromEntries(
    Object.entries(params).map(([key, value]) => [
      key,
      MUSIC_TOKEN.test(value) ? `{{${value}}}` : value,
    ]),
  );
  return t(`prompt.${exercise.type}`, { ...values, context: params.direction });
}

/**
 * One exercise: prompt, stimuli, response widget, submit button and feedback.
 * It is driven entirely by the stimulus and response kinds the server sent.
 *
 * Give it a `key` per exercise: its draft answer is local state.
 */
export function ExerciseView({
  exercise,
  result,
  feedback,
  sending,
  waiting,
  error,
  readOnly = false,
  onSubmit,
}: ExerciseViewProps) {
  const { t } = useTranslation('exercises');
  const prompt = usePrompt(exercise);
  const [draft, setDraft] = useState<Answer | null>(null);
  const graded = revealed(result);
  const done = Boolean(graded) || readOnly;
  const busy = sending || waiting;

  // The registries are typed per kind; the lookup by a runtime kind erases that link.
  const Response = RESPONSES[exercise.response.kind] as ComponentType<ResponseProps<ResponseSpec>>;

  return (
    <section className="space-y-5">
      {/* No hints here: a definition next to a question would answer it. */}
      <h2 className="text-lg font-semibold sm:text-xl">
        <RichText text={prompt} />
      </h2>

      {(exercise.stimuli ?? []).map((stimulus, index) => {
        const StimulusView = STIMULI[stimulus.kind] as ComponentType<StimulusProps<Stimulus>>;
        return <StimulusView key={index} spec={stimulus} index={index} disabled={done} />;
      })}

      <Response
        spec={exercise.response}
        initial={result?.answer ?? null}
        onChange={setDraft}
        disabled={done || busy}
        result={result}
      />

      {graded ? <Verdict result={graded} /> : null}

      {done ? null : (
        <div className="space-y-3">
          {result ? <p className="text-sm text-muted">{t('feedback.saved')}</p> : null}
          {waiting ? (
            <Alert tone="warn" live>
              {t('feedback.waiting')}
            </Alert>
          ) : null}
          {error ? (
            <Alert tone="bad" live>
              {error}
            </Alert>
          ) : null}
          <Button
            size="lg"
            disabled={draft === null || busy}
            onClick={() => draft && onSubmit(draft)}
          >
            {sending
              ? t('actions.sending')
              : feedback === 'immediate'
                ? t('actions.check')
                : result
                  ? t('actions.change')
                  : t('actions.answer')}
          </Button>
        </div>
      )}
    </section>
  );
}

function Verdict({ result }: { result: ItemResult }) {
  const { t } = useTranslation('exercises');
  const score = result.score ?? 0;
  if (result.correct) {
    return (
      <Alert tone="ok" live title={t('feedback.correct')}>
        {score < 1 ? t('feedback.accuracy', { percent: Math.round(score * 100) }) : null}
      </Alert>
    );
  }
  return (
    <Alert tone="bad" live title={t('feedback.incorrect')}>
      {score > 0 ? t('feedback.partial', { percent: Math.round(score * 100) }) : null}
    </Alert>
  );
}
