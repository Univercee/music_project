import { useState } from 'react';

import { BottomTabBar } from '../components/BottomTabBar';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Chip } from '../components/Chip';
import { LessonCard } from '../components/LessonCard';
import { Meter } from '../components/Progress';
import { ResonatorCard } from '../components/ResonatorCard';
import { ScaleDegree } from '../components/ScaleDegree';
import { SearchField } from '../components/SearchField';
import { SegmentedControl } from '../components/SegmentedControl';
import { ToolTile } from '../components/ToolTile';
import { TopBar } from '../components/TopBar';
import { Toggle } from '../components/Toggle';
import { Tuner } from '../components/Tuner';
import { BREAKPOINTS, type Device } from '../tokens';

import { DEGREES, LINKS, MODES, TABS, type Mode } from './data';
import { Section } from './Layout';
import styles from './screen.module.css';

/**
 * One screen of the application built from the kit alone, at the chosen device.
 * The layout around the components is the screen's own (screen.module.css); the
 * sizes inside them come from the device pinned on the frame.
 *
 * `fluid`: the device is the window's own, so the frame takes the window's width.
 * Otherwise it has the reference width of the device and scrolls sideways if the
 * window is narrower: a desktop layout squeezed into a phone would show nothing true.
 */
export function Screen({ device, fluid }: { device: Device; fluid: boolean }) {
  const [mode, setMode] = useState<Mode>('melody');
  const [tonic, setTonic] = useState('I');
  const [reference, setReference] = useState(true);
  const [double, setDouble] = useState(false);
  const [section, setSection] = useState('overview');
  const mobile = device === 'mobile';

  return (
    <Section id="screen" number="04" title="Экран" note={`Собран только из компонентов кита · ${device} · ${BREAKPOINTS[device].width} px`}>
      <div className={styles.viewport}>
        <div
          className={styles.screen}
          data-device={device}
          style={fluid ? { width: '100%', maxWidth: device === 'desktop' ? BREAKPOINTS.desktop.width : undefined } : { width: BREAKPOINTS[device].width }}
        >
          <TopBar brand="Harmonic Solfeggio" links={LINKS} activeId={section} onNavigate={setSection} navLabel="Разделы приложения" badge={<Chip tone="success">v3.0 Laurel</Chip>} pitch="A4 = 440 Hz" onMenu={() => undefined} menuLabel="Настройки" accountLabel="Профиль" />
          <main className={styles.main}>
            <div className={styles.hero}>
              <div className={styles.lead}>
                <div className={styles.meta}>
                  <Chip tone="success">Урок 14</Chip>
                  <span className={`hs-overline ${styles.muted}`}>Модуль III · Лады</span>
                </div>
                <h3 className="hs-display">Модальные лады и интонационный слух</h3>
                <p className={`hs-body-l ${styles.muted}`}>Спойте ступени лада, сверяясь с тюнером: система покажет отклонение в центах и отметит ступени, взятые чисто.</p>
              </div>
              <div className={styles.actions}>
                <Button variant="primary" icon="play-circle" fullWidth={mobile}>
                  Начать диктант
                </Button>
                <Button variant="secondary" icon="mic" fullWidth={mobile}>
                  Спеть в ладу
                </Button>
                {mobile ? null : (
                  <Button variant="ghost" icon="score">
                    Партитура нот
                  </Button>
                )}
              </div>
            </div>

            <div className={styles.practice}>
              <Tuner title="Интонационный тюнер" note="G4 Sol • 392.2 Hz" cents={1.8} deviationLabel="Отклонение:" status="Чистый унисон" references={['432 Hz', '440 Hz', '444 Hz']} activeReference="440 Hz" referencesLabel="Эталон строя" calibration="Калибровка активна" headingLevel={4} />
              <Card>
                <h4 className="hs-h3">Ступени лада</h4>
                <SegmentedControl label="Режим упражнения" options={MODES} value={mode} onChange={setMode} />
                <span className={`hs-overline ${styles.muted}`}>Выбор активной ступени</span>
                <div className={styles.degrees}>
                  {DEGREES.map(([degree, syllable]) => (
                    <ScaleDegree key={degree} degree={degree} syllable={syllable} state={degree === tonic ? 'tonic' : degree === 'V' ? 'sung' : 'default'} onClick={() => setTonic(degree)} />
                  ))}
                </div>
                <Card tone="sunken" radius="md" className={styles.accuracy}>
                  <span className="hs-overline">Точность слуха за сессию</span>
                  <Meter label="Интервалы вверх" value={94} />
                  <Meter label="Трезвучия в ладу" value={88} tone="lavender" />
                  <Meter label="Септаккорды на слух" value={76} tone="soft" />
                </Card>
              </Card>
            </div>

            <div className={styles.library}>
              <LessonCard tag="Урок 14" duration="12 мин" title="Квинтовый круг и разрешение неустойчивых ступеней" description="Интонационная работа над вводными тонами VII и II в мажорных трезвучиях." progress={82} progressLabel="Прогресс ступени" actionLabel="Продолжить" headingLevel={4} />
              <ResonatorCard tag="Резонатор" title="Чистый тон Solfeggio 528 Hz" description="Частота трансформации и гармонизации слухового нерва в покое." parameter={{ label: 'Синусоида 1.0', value: '-12 dB' }} actionLabel="Подать резонанс" headingLevel={4} />
              <div className={styles.tools}>
                <ToolTile icon="metronome" title="Метроном" value="120 BPM" meta="4/4" tone="lavender" />
                <ToolTile icon="tuning-fork" title="Камертон" value="440.00 Hz" meta="A4" tone="olive" />
                <ToolTile icon="shuffle" title="Генератор" value="Ч.4 • М.6" meta="Случайный" tone="neutral" />
                <ToolTile icon="dictation" title="Диктант" value="8 тактов" meta="Экзамен" tone="solid" />
              </div>
            </div>

            <div className={styles.settings}>
              <Card radius="md">
                <h4 className="hs-h3">Поиск по гаммам</h4>
                <SearchField label="Поиск по гаммам" defaultValue="G-dur соль мажор" onVoice={() => undefined} voiceLabel="Голосовой ввод" />
                <p className={`hs-body-s ${styles.muted}`}>Распознавание голоса и клавиатурный ввод знаков (диез ♯, бемоль ♭).</p>
              </Card>
              <Card radius="md">
                <h4 className="hs-h3">Режимы воспроизведения</h4>
                <Toggle label="Аудио-ориентир камертона" description="Непрерывный тон A4" checked={reference} onChange={setReference} />
                <Toggle label="Гармонический дубль" description="Добавлять терцию" checked={double} onChange={setDouble} />
              </Card>
              <Card radius="md">
                <h4 className="hs-h3">Состояния</h4>
                <div className={styles.chips}>
                  <Chip tone="success" icon="check-circle">
                    Освоено 100%
                  </Chip>
                  <Chip tone="focus" icon="focus">
                    Текущий фокус
                  </Chip>
                  <Chip tone="locked" icon="lock">
                    Заблокировано
                  </Chip>
                  <Chip tone="accent">528 Hz Sol</Chip>
                  <Chip tone="neutral">Дорийский лад</Chip>
                </div>
              </Card>
            </div>
          </main>
          {mobile ? <BottomTabBar label="Разделы" items={TABS} activeId={section} onSelect={setSection} className={styles.tabs} /> : null}
        </div>
      </div>
    </Section>
  );
}
