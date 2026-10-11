import type { ReactNode } from 'react';

import { cx } from '../../lib/cx';
import { Button } from '../Button';
import { Card } from '../Card';
import { Chip } from '../Chip';
import { Progress } from '../Progress';

import styles from './LessonCard.module.css';

export interface LessonCardProps {
  /** A short label above the title: "Lesson 14". */
  tag: string;
  /** How long it takes: "12 min". */
  duration?: string;
  title: string;
  description?: ReactNode;
  /** 0 to 100. Without it the card shows no progress. */
  progress?: number;
  progressLabel?: string;
  actionLabel: string;
  onAction?: () => void;
  /** Level of the title in the page outline. */
  headingLevel?: 2 | 3 | 4;
  className?: string;
}

/** A lesson in a list: what it is, how far the learner has got, and the way in. */
export function LessonCard({
  tag,
  duration,
  title,
  description,
  progress,
  progressLabel = 'Progress',
  actionLabel,
  onAction,
  headingLevel = 3,
  className,
}: LessonCardProps) {
  const Heading = `h${headingLevel}` as const;
  return (
    <Card className={cx(styles.card, className)}>
      <div className={styles.meta}>
        <Chip tone="success">{tag}</Chip>
        {duration ? <span className={styles.duration}>{duration}</span> : null}
      </div>
      <Heading className={styles.title}>{title}</Heading>
      {description ? <p className={styles.description}>{description}</p> : null}
      {progress === undefined ? null : (
        <div className={styles.progress}>
          <div className={styles.progressRow}>
            <span>{progressLabel}</span>
            <span className={styles.percent}>{Math.round(progress)}%</span>
          </div>
          <Progress value={progress} label={progressLabel} />
        </div>
      )}
      <Button variant="ghost" icon="arrow-right" fullWidth className={styles.action} onClick={onAction}>
        {actionLabel}
      </Button>
    </Card>
  );
}
