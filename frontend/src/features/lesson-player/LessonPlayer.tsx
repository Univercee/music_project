import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { BlockView } from '@/content-blocks/BlockView';
import { positionQueued } from '@/features/outbox/outboxSlice';
import { RichText } from '@/music/text/RichText';
import { contentApi } from '@/shared/api/endpoints';
import type { LessonOut, LessonProgress } from '@/shared/api/types';
import { useAppDispatch } from '@/shared/lib/hooks';
import { Button } from '@/shared/ui/Button';
import { Card, ProgressBar } from '@/shared/ui/primitives';

import { PracticeStepView } from './PracticeStepView';

interface LessonPlayerProps {
  lesson: LessonOut;
  /** The step to open: where the learner stopped last time. */
  initialStep: number;
  /** Move between steps freely, without doing the practice first. For the author. */
  unrestricted?: boolean;
}

/**
 * Walks through a lesson's steps: theory to read and hear, practice to do.
 * The furthest step reached is saved, so the lesson can be resumed on any device.
 */
export function LessonPlayer({ lesson, initialStep, unrestricted = false }: LessonPlayerProps) {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const total = lesson.steps.length;
  const [index, setIndex] = useState(() => Math.min(Math.max(initialStep, 0), total - 1));
  const [practiceDone, setPracticeDone] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const step = lesson.steps[index]!;
  const last = index === total - 1;

  const goTo = (next: number) => {
    setIndex(next);
    setPracticeDone(false);
  };

  useEffect(() => {
    // Shown at once wherever this lesson's progress is on screen; the outbox
    // delivers it to the server.
    const advance = (entry: LessonProgress | undefined) => {
      if (!entry) return;
      entry.lastStep = Math.max(entry.lastStep, index);
      if (entry.status === 'not_started') entry.status = 'in_progress';
    };
    dispatch(contentApi.util.updateQueryData('getLessonProgress', lesson.id, advance));
    if (lesson.courseId) {
      dispatch(
        contentApi.util.updateQueryData('getCourseProgress', lesson.courseId, (progress) =>
          advance(progress.lessons[lesson.id]),
        ),
      );
    }
    dispatch(positionQueued({ lessonId: lesson.id, stepIndex: index }));
    heading.current?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }, [dispatch, lesson.id, lesson.courseId, index]);

  const onPracticeComplete = useCallback((complete: boolean) => setPracticeDone(complete), []);
  const blocked = step.kind === 'practice' && !practiceDone && !unrestricted;

  return (
    <article>
      <header className="mb-5">
        <p className="text-sm text-muted">
          <RichText text={lesson.title} />
        </p>
        <div className="mt-2 flex items-center gap-3">
          <ProgressBar value={(index + 1) / total} label={t('lesson.progress')} />
          <span className="shrink-0 text-sm text-muted">
            {t('lesson.step', { current: index + 1, total })}
          </span>
        </div>
      </header>

      <Card className="space-y-6">
        <h1 ref={heading} tabIndex={-1} className="text-xl font-bold outline-none sm:text-2xl">
          <RichText text={step.title ?? lesson.title} />
        </h1>
        {step.kind === 'theory' ? (
          step.blocks.map((block, blockIndex) => <BlockView key={blockIndex} block={block} />)
        ) : (
          <PracticeStepView
            // A different practice step is a different attempt.
            key={step.id}
            lessonId={lesson.id}
            stepId={step.id}
            onCompleteChange={onPracticeComplete}
          />
        )}
      </Card>

      <nav className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <Button variant="secondary" disabled={index === 0} onClick={() => goTo(index - 1)}>
          {t('lesson.previous')}
        </Button>
        {blocked ? <span className="text-sm text-muted">{t('lesson.finishPractice')}</span> : null}
        {last ? (
          blocked ? (
            <Button disabled>{t('lesson.toTest')}</Button>
          ) : (
            <Link
              to={`/lessons/${lesson.id}/test`}
              className="inline-flex h-10 items-center rounded-lg bg-brand px-4 text-sm font-medium text-on-brand hover:bg-brand-strong"
            >
              {t('lesson.toTest')}
            </Link>
          )
        ) : (
          <Button disabled={blocked} onClick={() => goTo(index + 1)}>
            {t('lesson.next')}
          </Button>
        )}
      </nav>
    </article>
  );
}
