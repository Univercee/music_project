import { useState } from 'react';

import { SegmentedControl } from '../components/SegmentedControl';
import { BREAKPOINTS } from '../tokens';

import { Components } from './Components';
import { Foundations } from './Foundations';
import { Icons } from './Icons';
import { Screen } from './Screen';
import styles from './showcase.module.css';
import { useViewportDevice, type DeviceChoice } from './useDevice';

const CHOICES: { value: DeviceChoice; label: string }[] = [
  { value: 'auto', label: 'Авто' },
  { value: 'desktop', label: 'Desktop' },
  { value: 'tablet', label: 'Tablet' },
  { value: 'mobile', label: 'Mobile' },
];
const PARTS = [
  ['foundations', 'Основы'],
  ['icons', 'Иконки'],
  ['components', 'Компоненты'],
  ['screen', 'Экран'],
] as const;

/**
 * The showcase: everything the kit has, on one page. The device switch pins the
 * device for the components and the screen below; "Авто" follows the window.
 */
export function App() {
  const [choice, setChoice] = useState<DeviceChoice>('auto');
  const viewport = useViewportDevice();
  const device = choice === 'auto' ? viewport : choice;

  return (
    <div className={styles.page}>
      <header className={styles.toolbar}>
        <a href="#top" className={`hs-h3 ${styles.home}`}>
          Harmonic Solfeggio · UI Kit
        </a>
        <nav aria-label="Разделы кита" className={styles.parts}>
          {PARTS.map(([id, label]) => (
            <a key={id} href={`#${id}`} className="hs-label">
              {label}
            </a>
          ))}
        </nav>
        <SegmentedControl label="Устройство" options={CHOICES} value={choice} onChange={setChoice} className={styles.devices} />
      </header>

      <main id="top" className={styles.content}>
        <div className={styles.intro}>
          <p className={`hs-overline ${styles.accent}`}>Design system · React + TypeScript</p>
          <h1 className="hs-display">Harmonic Solfeggio — адаптивный UI Kit</h1>
          <p className={`hs-body-l ${styles.muted}`}>
            Токены, иконки и компоненты для трёх брейкпоинтов. Сейчас показано устройство{' '}
            <strong>
              {device} · {BREAKPOINTS[device].width} px
            </strong>
            {choice === 'auto' ? ' (по ширине окна)' : ' (выбрано вручную)'}.
          </p>
        </div>

        <Foundations />
        <Icons />
        {/* Pinned here: everything below is drawn for the chosen device. */}
        <div data-device={device} className={styles.pinned}>
          <Components />
        </div>
        <Screen device={device} fluid={choice === 'auto'} />
      </main>
    </div>
  );
}
