import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { ExerciseView } from '@/exercises/ExerciseView';
import { PlayCounterProvider, type PlayCounter } from '@/exercises/playCount';
import type { Answer, AttemptItem as Item, AttemptOut } from '@/shared/api/types';
import { useAppDispatch } from '@/shared/lib/hooks';

import { playKey, played, selectPlayCounts } from './playCountsSlice';
import { useAnswerDelivery } from './useAttempt';

interface AttemptItemProps {
  attempt: AttemptOut;
  item: Item;
  onSubmit: (itemIndex: number, answer: Answer) => void;
}

/** The plays used by one item, kept with the attempt so that they outlive the item's view. */
function usePlayCounts(attemptId: string, itemIndex: number): PlayCounter {
  const dispatch = useAppDispatch();
  const counts = useSelector(selectPlayCounts);
  return useMemo(
    () => ({
      count: (stimulus) => counts[playKey(attemptId, itemIndex, stimulus)] ?? 0,
      played: (stimulus) => {
        dispatch(played(playKey(attemptId, itemIndex, stimulus)));
      },
    }),
    [attemptId, itemIndex, counts, dispatch],
  );
}

/** One exercise of an attempt, wired to the delivery state of its answer. */
export function AttemptItem({ attempt, item, onSubmit }: AttemptItemProps) {
  const { t } = useTranslation();
  const delivery = useAnswerDelivery(attempt.id, item.index);
  const playCounts = usePlayCounts(attempt.id, item.index);
  const error = delivery.rejected
    ? t(`errors.${delivery.rejected}`, { defaultValue: t('errors.unknown') })
    : null;

  return (
    <PlayCounterProvider value={playCounts}>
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
    </PlayCounterProvider>
  );
}
