import type { ReactNode } from 'react';

import { cx } from '../../lib/cx';
import { Icon } from '../Icon';
import { IconButton } from '../IconButton';

import styles from './TopBar.module.css';

export interface TopBarLink {
  id: string;
  label: string;
  href?: string;
}

export interface TopBarProps {
  /** The name of the product, beside the logo. */
  brand: string;
  /** Sections, most important first: a tablet shows the first four, a phone none. */
  links: readonly TopBarLink[];
  activeId: string;
  onNavigate?: (id: string) => void;
  /** Name of the navigation landmark. */
  navLabel?: string;
  /** A small label after the brand, such as a version. */
  badge?: ReactNode;
  /** The reference pitch, shown on desktop: "A4 = 440 Hz". */
  pitch?: string;
  /** Called by the settings button, which tablets and phones show. */
  onMenu?: () => void;
  menuLabel?: string;
  /** Called by the avatar. */
  onAccount?: () => void;
  accountLabel?: string;
  className?: string;
}

/**
 * The header of the application. What it shows follows the device: the whole
 * navigation on desktop, four sections on a tablet, and on a phone only the title of
 * the current section, with the sections themselves in the BottomTabBar.
 */
export function TopBar({
  brand,
  links,
  activeId,
  onNavigate,
  navLabel = 'Main',
  badge,
  pitch,
  onMenu,
  menuLabel = 'Settings',
  onAccount,
  accountLabel = 'Account',
  className,
}: TopBarProps) {
  const current = links.find((link) => link.id === activeId);
  return (
    <header className={cx(styles.bar, className)}>
      <div className={styles.brand}>
        <Icon name="logo" size={24} className={styles.logo} />
        <span className={styles.name}>{brand}</span>
        {badge}
      </div>
      <div className={styles.section}>
        <span className={styles.tile}>
          <Icon name="library" size={18} />
        </span>
        <span className={styles.sectionText}>
          <span className={styles.sectionTitle}>{current?.label ?? brand}</span>
          <span className={styles.sectionBrand}>{brand}</span>
        </span>
      </div>

      <nav aria-label={navLabel} className={styles.nav}>
        {links.map((link, index) => (
          <a
            key={link.id}
            href={link.href ?? `#${link.id}`}
            aria-current={link.id === activeId ? 'page' : undefined}
            className={cx(styles.link, index >= 4 && styles.more)}
            onClick={(event) => {
              if (!onNavigate) return;
              event.preventDefault();
              onNavigate(link.id);
            }}
          >
            {link.label}
          </a>
        ))}
      </nav>

      <div className={styles.actions}>
        {pitch ? (
          <span className={styles.pitch}>
            <span className={styles.dot} aria-hidden />
            {pitch}
          </span>
        ) : null}
        {onMenu ? (
          <IconButton icon="tune" variant="ghost" label={menuLabel} className={styles.menu} onClick={onMenu} />
        ) : null}
        <button type="button" className={styles.avatar} aria-label={accountLabel} title={accountLabel} onClick={onAccount}>
          <Icon name="user" size={16} />
        </button>
      </div>
    </header>
  );
}
