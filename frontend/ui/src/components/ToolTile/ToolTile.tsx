import { cx } from '../../lib/cx';
import { Icon, type IconName } from '../Icon';

import styles from './ToolTile.module.css';

export type ToolTileTone = 'lavender' | 'olive' | 'neutral' | 'solid';

export interface ToolTileProps {
  icon: IconName;
  title: string;
  /** The tool's current setting, in mono: "120 BPM". */
  value: string;
  /** A short note in the corner: "4/4". */
  meta?: string;
  tone?: ToolTileTone;
  /** With it the whole tile is a button that opens the tool. */
  onOpen?: () => void;
  className?: string;
}

/** A quick tool: the metronome, the tuning fork, a generator. */
export function ToolTile({ icon, title, value, meta, tone = 'lavender', onOpen, className }: ToolTileProps) {
  const content = (
    <>
      <span className={styles.top}>
        <span className={cx(styles.iconTile, styles[`${tone}Tile`])}>
          <Icon name={icon} size={20} />
        </span>
        {meta ? <span className={cx(styles.meta, styles[`${tone}Text`])}>{meta}</span> : null}
      </span>
      <span className={styles.body}>
        <span className={styles.title}>{title}</span>
        <span className={cx(styles.value, styles[`${tone}Text`])}>{value}</span>
      </span>
    </>
  );
  return onOpen ? (
    <button type="button" className={cx(styles.tile, styles.interactive, className)} data-tone={tone} onClick={onOpen}>
      {content}
    </button>
  ) : (
    <div className={cx(styles.tile, className)} data-tone={tone}>
      {content}
    </div>
  );
}
