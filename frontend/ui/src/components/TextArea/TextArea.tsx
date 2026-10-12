import { useId, type TextareaHTMLAttributes } from 'react';

import { cx } from '../../lib/cx';

import styles from './TextArea.module.css';

export interface TextAreaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  /** Shown above the field; it is the field's name. */
  label: string;
  /** A line under the field: what to write, or what is wrong with it. */
  hint?: string;
}

/** Several lines of text with their label: a reason, a note, a comment. */
export function TextArea({ label, hint, className, id: given, rows = 3, ...rest }: TextAreaProps) {
  const generated = useId();
  const id = given ?? generated;
  return (
    <div className={cx(styles.field, className)}>
      <label htmlFor={id} className={styles.label}>
        {label}
      </label>
      <textarea id={id} rows={rows} aria-describedby={hint ? `${id}-hint` : undefined} className={styles.input} {...rest} />
      {hint ? (
        <p id={`${id}-hint`} className={styles.hint}>
          {hint}
        </p>
      ) : null}
    </div>
  );
}
