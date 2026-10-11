import type { ButtonHTMLAttributes } from 'react';

import { cx } from '../../lib/cx';

import styles from './ScaleDegree.module.css';

export type ScaleDegreeState = 'default' | 'tonic' | 'sung';

export interface ScaleDegreeProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  /** The roman numeral of the degree: I … VII. */
  degree: string;
  /** Its syllable: Do, Re, Mi… */
  syllable: string;
  /** tonic: the degree chosen now; sung: taken in tune. */
  state?: ScaleDegreeState;
}

/** One degree of a scale, as a key to press. A row of them is a scale. */
export function ScaleDegree({
  degree,
  syllable,
  state = 'default',
  className,
  type = 'button',
  ...rest
}: ScaleDegreeProps) {
  return (
    <button
      type={type}
      className={cx(styles.degree, styles[state], className)}
      aria-pressed={state === 'tonic'}
      data-state={state}
      {...rest}
    >
      {/* The space keeps the two words apart in the accessible name: "I Do", not "IDo". */}
      <span className={styles.numeral}>{degree}</span>{' '}
      <span className={styles.syllable}>{syllable}</span>
    </button>
  );
}
