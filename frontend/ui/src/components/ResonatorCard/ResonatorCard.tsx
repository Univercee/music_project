import type { ReactNode } from 'react';

import { cx } from '../../lib/cx';
import { Button } from '../Button';
import { Card } from '../Card';
import { Icon, type IconName } from '../Icon';

import styles from './ResonatorCard.module.css';

export interface ResonatorCardProps {
  /** A short label above the title: "Resonator". */
  tag: string;
  title: string;
  description?: ReactNode;
  /** One setting of the sound: what it is and its value. */
  parameter?: { label: string; value: string; icon?: IconName };
  actionLabel: string;
  actionIcon?: IconName;
  onAction?: () => void;
  headingLevel?: 2 | 3 | 4;
  className?: string;
}

/** The dark accent card: one sound, one setting, one action. One per screen at most. */
export function ResonatorCard({
  tag,
  title,
  description,
  parameter,
  actionLabel,
  actionIcon = 'speaker',
  onAction,
  headingLevel = 3,
  className,
}: ResonatorCardProps) {
  const Heading = `h${headingLevel}` as const;
  return (
    <Card tone="inverse" className={cx(styles.card, className)}>
      <div className={styles.meta}>
        <span className={styles.tag}>{tag}</span>
        <Icon name="waveform" size={18} className={styles.wave} />
      </div>
      <Heading className={styles.title}>{title}</Heading>
      {description ? <p className={styles.description}>{description}</p> : null}
      {parameter ? (
        <div className={styles.parameter}>
          <span className={styles.parameterName}>
            <Icon name={parameter.icon ?? 'sine'} size={16} className={styles.parameterIcon} />
            {parameter.label}
          </span>
          <span className={styles.parameterValue}>{parameter.value}</span>
        </div>
      ) : null}
      <Button variant="secondary" icon={actionIcon} fullWidth className={styles.action} onClick={onAction}>
        {actionLabel}
      </Button>
    </Card>
  );
}
