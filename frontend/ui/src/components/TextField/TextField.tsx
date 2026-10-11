import { useId, type InputHTMLAttributes } from 'react';

import { cx } from '../../lib/cx';

import styles from './TextField.module.css';

export interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  /** Shown above the field; it is the field's name. */
  label: string;
  /** A line under the field: what to type, or what is wrong with it. */
  hint?: string;
}

/** One line of text with its label. 44, 48 or 52 px high, by device. */
export function TextField({ label, hint, className, id: given, ...rest }: TextFieldProps) {
  const generated = useId();
  const id = given ?? generated;
  return (
    <div className={cx(styles.field, className)}>
      <label htmlFor={id} className={styles.label}>
        {label}
      </label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} className={styles.input} {...rest} />
      {hint ? (
        <p id={`${id}-hint`} className={styles.hint}>
          {hint}
        </p>
      ) : null}
    </div>
  );
}
