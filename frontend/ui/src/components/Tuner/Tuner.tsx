import { cx } from '../../lib/cx';
import { Card } from '../Card';
import { Icon } from '../Icon';

import styles from './Tuner.module.css';

/** How far the scale reaches either way, in cents. */
export const TUNER_RANGE = 50;

/** Where the needle stands for a deviation: 0 at the far flat end, 1 at the far sharp end. */
export function needlePosition(cents: number): number {
  const bounded = Math.min(TUNER_RANGE, Math.max(-TUNER_RANGE, Number.isFinite(cents) ? cents : 0));
  return (bounded + TUNER_RANGE) / (2 * TUNER_RANGE);
}

export interface TunerProps {
  title: string;
  /** The note heard and its frequency: "G4 Sol • 392.2 Hz". */
  note: string;
  /** Deviation from the pure pitch, in cents; beyond ±50 the needle stays at the end. */
  cents: number;
  /** The words before the number: "Deviation:". */
  deviationLabel: string;
  /** The verdict in words: "Pure unison". The number alone is not a verdict. */
  status?: string;
  /** Reference pitches to choose from. */
  references?: readonly string[];
  activeReference?: string;
  onReferenceChange?: (reference: string) => void;
  referencesLabel?: string;
  /** A line about the state of the microphone: "Calibrated". */
  calibration?: string;
  headingLevel?: 2 | 3 | 4;
  className?: string;
}

const TICKS = [-50, -37.5, -25, -12.5, 0, 12.5, 25, 37.5, 50];
const formatCents = (cents: number) => `${cents > 0 ? '+' : ''}${cents.toFixed(1)} cent`;

/**
 * Shows how far a sung note is from the pure pitch. The scale runs from −50 to +50
 * cents; on a phone the labels thin out to the two ends and the centre, and the
 * footer stacks.
 */
export function Tuner({
  title,
  note,
  cents,
  deviationLabel,
  status,
  references = [],
  activeReference,
  onReferenceChange,
  referencesLabel = 'Reference pitch',
  calibration,
  headingLevel = 3,
  className,
}: TunerProps) {
  const Heading = `h${headingLevel}` as const;
  const position = needlePosition(cents);
  return (
    <Card tone="inverse" className={cx(styles.tuner, className)}>
      <div className={styles.header}>
        <span className={styles.titleRow}>
          <span className={styles.dot} aria-hidden />
          <Heading className={styles.title}>{title}</Heading>
        </span>
        <span className={styles.note}>
          <Icon name="waveform" size={14} />
          {note}
        </span>
      </div>

      <div className={styles.scale}>
        <div className={styles.labels} aria-hidden>
          <span>−50</span>
          <span className={styles.minor}>−25</span>
          <span className={styles.zero}>0</span>
          <span className={styles.minor}>+25</span>
          <span>+50</span>
        </div>
        <div
          role="meter"
          aria-label={title}
          aria-valuemin={-TUNER_RANGE}
          aria-valuemax={TUNER_RANGE}
          aria-valuenow={Math.round(Math.min(TUNER_RANGE, Math.max(-TUNER_RANGE, cents)) * 10) / 10}
          aria-valuetext={status ? `${formatCents(cents)}, ${status}` : formatCents(cents)}
          className={styles.track}
        >
          {TICKS.map((tick, index) => (
            <span key={tick} className={cx(styles.tick, tick === 0 && styles.centre, index % 2 === 1 && styles.short)} />
          ))}
          <span className={styles.needle} style={{ left: `calc(24px + (100% - 48px) * ${position})` }} />
        </div>
        <div className={styles.readout}>
          <span className={styles.deviation}>
            {deviationLabel} <span className={styles.value}>{formatCents(cents)}</span>
          </span>
          {status ? <span className={styles.status}>{status}</span> : null}
        </div>
      </div>

      {references.length > 0 || calibration ? (
        <div className={styles.footer}>
          {references.length > 0 ? (
            <div role="group" aria-label={referencesLabel} className={styles.references}>
              {references.map((reference) => (
                <button
                  key={reference}
                  type="button"
                  aria-pressed={reference === activeReference}
                  className={styles.reference}
                  onClick={() => onReferenceChange?.(reference)}
                >
                  {reference}
                </button>
              ))}
            </div>
          ) : null}
          {calibration ? (
            <span className={styles.calibration}>
              <Icon name="check-circle" size={16} />
              {calibration}
            </span>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}
