import type { ButtonHTMLAttributes, ReactNode } from 'react';

import { cx } from '../../lib/cx';
import { Icon, type IconName } from '../Icon';

import styles from './Button.module.css';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** primary: the one main action; secondary: singing and sound; ghost: everything else. */
  variant?: ButtonVariant;
  /** Shown before the label. */
  icon?: IconName;
  /**
   * The action is on right now (playing, listening, chosen). Announced as a pressed
   * toggle; leave undefined for a button that is not a toggle.
   */
  pressed?: boolean;
  /** Take the whole width of the container: how actions stack on a phone. */
  fullWidth?: boolean;
  children: ReactNode;
}

/** A labelled action. Its height follows the device: 36, 40 or 44 px. */
export function Button({
  variant = 'primary',
  icon,
  pressed,
  fullWidth = false,
  className,
  type = 'button',
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cx(styles.button, styles[variant], fullWidth && styles.fullWidth, className)}
      aria-pressed={pressed}
      data-variant={variant}
      {...rest}
    >
      {icon ? <Icon name={icon} size="var(--hs-button-icon)" className={styles.icon} /> : null}
      <span>{children}</span>
    </button>
  );
}
