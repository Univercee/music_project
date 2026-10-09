import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import { cn } from '@/shared/lib/cn';

import { useAudio } from '../audio/AudioProvider';
import { useMusicFormatter } from '../i18n/MusicI18n';
import { midiOf, pitchFromMidi } from '../theory/pitch';

interface PianoKeyboardProps {
  /** Lowest and highest key, e.g. "C4" and "B4". */
  low: string;
  high: string;
  /** Keys shown as chosen. Matched by sound, so "Db4" lights the same key as "C#4". */
  selected?: string[];
  /** Keys that are given and cannot be toggled. */
  locked?: string[];
  /** Verdict colour for the selected keys after grading. */
  mark?: boolean | null;
  /** Print note names on the white keys. */
  labels?: boolean;
  /** Called with the key's pitch, spelled with sharps. Omit for a display-only keyboard. */
  onPress?: (pitch: string) => void;
  disabled?: boolean;
}

const BLACK = new Set([1, 3, 6, 8, 10]);
const WHITE_WIDTH = 40;
const WHITE_HEIGHT = 150;
const BLACK_WIDTH = 24;
const BLACK_HEIGHT = 94;
/** Narrowest a white key may be drawn, in CSS pixels. */
const MIN_KEY_WIDTH = 34;

interface Key {
  midi: number;
  pitch: string;
  black: boolean;
  x: number;
}

function layoutKeys(low: string, high: string): { keys: Key[]; width: number } {
  const keys: Key[] = [];
  let whites = 0;
  for (let midi = midiOf(low); midi <= midiOf(high); midi += 1) {
    const black = BLACK.has(midi % 12);
    keys.push({
      midi,
      pitch: pitchFromMidi(midi),
      black,
      x: black ? whites * WHITE_WIDTH - BLACK_WIDTH / 2 : whites * WHITE_WIDTH,
    });
    if (!black) whites += 1;
  }
  return { keys, width: whites * WHITE_WIDTH };
}

/** An on-screen piano. Pressing a key sounds it and reports its pitch. */
export function PianoKeyboard({
  low,
  high,
  selected = [],
  locked = [],
  mark,
  labels = true,
  onPress,
  disabled,
}: PianoKeyboardProps) {
  const { t } = useTranslation('music');
  const { getEngine } = useAudio();
  const formatter = useMusicFormatter();
  const { keys, width } = useMemo(() => layoutKeys(low, high), [low, high]);
  const selectedMidi = new Set(selected.map((pitch) => midiOf(pitch)));
  const lockedMidi = new Set(locked.map((pitch) => midiOf(pitch)));
  const interactive = Boolean(onPress) && !disabled;

  const press = (key: Key) => {
    void getEngine()
      .then((engine) => engine.playNotes([key.pitch]))
      .catch(() => undefined);
    if (interactive && !lockedMidi.has(key.midi)) onPress?.(key.pitch);
  };

  // A piano's keys are white and black whatever the colour theme: fixed colours here,
  // theme colours only for what the learner chose.
  const fill = (key: Key): string => {
    if (lockedMidi.has(key.midi)) return 'fill-slate-400';
    if (selectedMidi.has(key.midi)) {
      if (mark === true) return 'fill-ok';
      if (mark === false) return 'fill-bad';
      // A keyboard that only illustrates something marks its keys more quietly.
      return onPress ? 'fill-brand' : 'fill-indigo-300';
    }
    return key.black ? 'fill-slate-900' : 'fill-white';
  };

  const labelFill = (key: Key): string => {
    if (!selectedMidi.has(key.midi) && !lockedMidi.has(key.midi)) return 'fill-slate-500';
    return onPress || mark != null ? 'fill-on-brand' : 'fill-slate-900';
  };

  // Black keys are drawn last so that they sit on top of the white ones.
  const ordered = [...keys.filter((key) => !key.black), ...keys.filter((key) => key.black)];
  const whiteKeys = width / WHITE_WIDTH;

  return (
    <div className="w-full overflow-x-auto">
      <svg
        role="group"
        aria-label={t('keyboard.label')}
        viewBox={`0 0 ${width} ${WHITE_HEIGHT}`}
        className="mx-auto block h-auto w-full touch-manipulation select-none"
        // Keys stay wide enough to hit with a finger; a long keyboard scrolls sideways.
        style={{ maxWidth: width * 1.5, minWidth: whiteKeys * MIN_KEY_WIDTH }}
      >
        {ordered.map((key) => {
          const name = formatter.note(key.pitch);
          const chosen = selectedMidi.has(key.midi) || lockedMidi.has(key.midi);
          const keyWidth = key.black ? BLACK_WIDTH : WHITE_WIDTH;
          return (
            <g key={key.midi}>
              <rect
                role="button"
                tabIndex={0}
                aria-label={name}
                aria-pressed={chosen}
                aria-disabled={!interactive || lockedMidi.has(key.midi)}
                x={key.x}
                y={0}
                width={keyWidth}
                height={key.black ? BLACK_HEIGHT : WHITE_HEIGHT}
                rx={4}
                className={cn('stroke-slate-600', fill(key), 'cursor-pointer outline-offset-[-3px]')}
                strokeWidth={1}
                onPointerDown={(event) => {
                  event.preventDefault();
                  press(key);
                }}
                onKeyDown={(event) => {
                  if (event.key !== 'Enter' && event.key !== ' ') return;
                  event.preventDefault();
                  press(key);
                }}
              />
              {labels && !key.black ? (
                <text
                  x={key.x + keyWidth / 2}
                  y={WHITE_HEIGHT - 12}
                  textAnchor="middle"
                  className={cn('pointer-events-none text-[11px]', labelFill(key))}
                >
                  {formatter.note(key.pitch.replace(/\d$/, ''))}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
