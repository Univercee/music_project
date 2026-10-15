import { skipToken } from '@reduxjs/toolkit/query';
import { useCallback, useEffect, useState } from 'react';
import { useSelector } from 'react-redux';

import {
  answerQueued,
  selectAnswerDelivery,
  selectUndeliveredAnswers,
  type AnswerDelivery,
  type WithOutbox,
} from '@/features/outbox/outboxSlice';
import { ensureSession, useGetAttemptQuery, useStartAttemptMutation } from '@/shared/api/endpoints';
import type { Answer, AttemptKind, AttemptOut } from '@/shared/api/types';
import { useAppDispatch } from '@/shared/lib/hooks';
import { useContentLocale } from '@/shared/lib/locale';

export interface UseAttempt {
  attempt: AttemptOut | undefined;
  /** Why the attempt could not be opened (e.g. the target is still locked). */
  error: unknown;
  /** Begin a new attempt; `discard` abandons the open one first. */
  startNew: (options?: { discard?: boolean }) => void;
  submit: (itemIndex: number, answer: Answer) => void;
}

/**
 * Opens the learner's attempt for a practice step, lesson test or topic check.
 *
 * The server resumes an open attempt rather than creating another one, so a page
 * reload continues with the same questions and saved answers. The attempt is
 * read from the API cache, which answer deliveries from the outbox keep current.
 *
 * Without an account, opening one first makes a guest (`ensureSession`): what it
 * does is kept, and moves into the account it signs in to.
 */
export function useAttempt(kind: AttemptKind, targetId: string): UseAttempt {
  const lang = useContentLocale();
  const dispatch = useAppDispatch();
  const [start, startState] = useStartAttemptMutation();
  const target = `${kind}:${targetId}`;
  // Remembered together with its target, so that an id never outlives the target it was for.
  const [opened, setOpened] = useState<{ target: string; id: string } | null>(null);
  const attemptId = opened?.target === target ? opened.id : null;

  const open = useCallback(
    async (restart: boolean) => {
      await dispatch(ensureSession(lang)).unwrap();
      return start({ kind, targetId, restart, lang }).unwrap();
    },
    // Changing the language re-reads the attempt (below); it must not start a new one.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [start, kind, targetId, dispatch],
  );

  useEffect(() => {
    let cancelled = false;
    open(false).then(
      (attempt) => {
        if (!cancelled) setOpened({ target, id: attempt.id });
      },
      () => undefined, // surfaced through `startState.error`
    );
    return () => {
      cancelled = true;
    };
  }, [open, target]);

  const { data: attempt } = useGetAttemptQuery(attemptId ? { id: attemptId, lang } : skipToken);

  const startNew = useCallback(
    (options?: { discard?: boolean }) => {
      open(options?.discard ?? false).then(
        (next) => setOpened({ target, id: next.id }),
        () => undefined,
      );
    },
    [open, target],
  );

  const submit = useCallback(
    (itemIndex: number, answer: Answer) => {
      if (attemptId) dispatch(answerQueued({ attemptId, itemIndex, answer, lang }));
    },
    [attemptId, dispatch, lang],
  );

  return { attempt, error: attempt ? undefined : startState.error, startNew, submit };
}

/** Where the answer to one item is on its way to the server. */
export function useAnswerDelivery(attemptId: string, itemIndex: number): AnswerDelivery {
  const sending = useSelector(
    (state: WithOutbox) => selectAnswerDelivery(state, attemptId, itemIndex).sending,
  );
  const waiting = useSelector(
    (state: WithOutbox) => selectAnswerDelivery(state, attemptId, itemIndex).waiting,
  );
  const rejected = useSelector(
    (state: WithOutbox) => selectAnswerDelivery(state, attemptId, itemIndex).rejected,
  );
  return { sending, waiting, rejected };
}

export function useUndeliveredAnswers(attemptId: string): number {
  return useSelector((state: WithOutbox) => selectUndeliveredAnswers(state, attemptId));
}
