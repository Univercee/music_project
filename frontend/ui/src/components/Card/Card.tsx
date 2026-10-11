import type { HTMLAttributes } from 'react';

import { cx } from '../../lib/cx';

import styles from './Card.module.css';

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  /** surface: the usual white card; sunken: a quieter block inside one; inverse: the dark accent. */
  tone?: 'surface' | 'sunken' | 'inverse';
  /** md: forms and small blocks; lg: content cards. */
  radius?: 'md' | 'lg';
}

/** The surface other things sit on. Padding follows the device. */
export function Card({ tone = 'surface', radius = 'lg', className, ...rest }: CardProps) {
  return <div className={cx(styles.card, styles[tone], styles[radius], className)} data-tone={tone} {...rest} />;
}
