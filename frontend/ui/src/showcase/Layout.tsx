import type { ReactNode } from 'react';

import styles from './showcase.module.css';

interface SectionProps {
  id: string;
  number: string;
  title: string;
  note: string;
  children: ReactNode;
}

/** A numbered part of the page, with an anchor the navigation links to. */
export function Section({ id, number, title, note, children }: SectionProps) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={styles.section}>
      <header className={styles.sectionHeader}>
        <h2 id={`${id}-title`} className={`hs-overline ${styles.sectionTitle}`}>
          {number} / {title}
        </h2>
        <span className={styles.rule} aria-hidden />
        <p className={`hs-label ${styles.sectionNote}`}>{note}</p>
      </header>
      {children}
    </section>
  );
}

interface BlockProps {
  title: string;
  note?: ReactNode;
  /** The import an application writes to use what the block shows. */
  usage?: string;
  wide?: boolean;
  children: ReactNode;
}

/** One thing on display: its name, a line about it, and the thing itself. */
export function Block({ title, note, usage, wide, children }: BlockProps) {
  return (
    <article className={wide ? `${styles.block} ${styles.wide}` : styles.block}>
      <header className={styles.blockHeader}>
        <h3 className="hs-h3">{title}</h3>
        {note ? <p className={`hs-body-s ${styles.muted}`}>{note}</p> : null}
        {usage ? <code className={`hs-mono ${styles.usage}`}>{usage}</code> : null}
      </header>
      {children}
    </article>
  );
}

/** A labelled group of samples inside a block: one state, one variant. */
export function Sample({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className={styles.sample}>
      <span className={`hs-caption ${styles.muted}`}>{label}</span>
      <div className={styles.sampleBody}>{children}</div>
    </div>
  );
}
