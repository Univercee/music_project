import { useTranslation } from 'react-i18next';

import { ExerciseView } from '@/exercises/ExerciseView';
import type { Answer, AttemptItem as Item, AttemptOut } from '@/shared/api/types';

import { useAnswerDelivery } from './useAttempt';

interface AttemptItemProps {
  attempt: AttemptOut;
  item: Item;
  onSubmit: (itemIndex: number, answer: Answer) => void;
}

/** One exercise of an attempt, wired to the delivery state of its answer. */
export function AttemptItem({ attempt, item, onSubmit }: AttemptItemProps) {
  const { t } = useTranslation();
  const delivery = useAnswerDelivery(attempt.id, item.index);
  const error = delivery.rejected
    ? t(`errors.${delivery.rejected}`, { defaultValue: t('errors.unknown') })
    : null;

  return (
    <ExerciseView
      // The draft answer is local state of the view: a new exercise needs a new instance.
      key={`${attempt.id}:${item.index}`}
      exercise={item.exercise}
      result={item.result}
      // Practice always marks at once, whatever the content says about tests.
      feedback={attempt.kind === 'practice' ? 'immediate' : attempt.feedback}
      sending={delivery.sending}
      waiting={delivery.waiting}
      error={error}
      readOnly={attempt.status !== 'in_progress'}
      onSubmit={(answer) => onSubmit(item.index, answer)}
    />
  );
}
