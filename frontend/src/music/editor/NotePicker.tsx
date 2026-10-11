import { useTranslation } from 'react-i18next';

import { cn } from '@/shared/lib/cn';

import { useMusicFormatter } from '../i18n/MusicI18n';
import { formatPitch, parsePitch } from '../theory/pitch';

const LETTERS = ['C', 'D', 'E', 'F', 'G', 'A', 'B'] as const;
const ALTERS = [
  { alter: 0, sign: '♮', name: 'natural' },
  { alter: 1, sign: '♯', name: 'sharp' },
  { alter: -1, sign: '♭', name: 'flat' },
  { alter: 2, sign: '𝄪', name: 'doubleSharp' },
  { alter: -2, sign: '𝄫', name: 'doubleFlat' },
] as const;
const OCTAVES = [1, 2, 3, 4, 5, 6, 7];
const FALLBACK = { letter: 'C', alter: 0, octave: 4 };

const select = 'h-10 rounded-lg border border-line bg-surface px-2 text-sm text-ink';

interface NotePickerProps {
  /** A pitch such as "F#4". Anything else is shown as middle C until it is changed. */
  value: string;
  onChange: (value: string) => void;
  /** What the note is: "Lowest note", "Root". Names the group for screen readers. */
  label: string;
  className?: string;
}

/**
 * Chooses one note: its name, its accidental, its octave. The name is shown the way
 * the reader names notes (letters or syllables); what is stored is always "F#4".
 */
export function NotePicker({ value, onChange, label, className }: NotePickerProps) {
  const { t } = useTranslation('music');
  const formatter = useMusicFormatter();
  let pitch = FALLBACK;
  try {
    pitch = parsePitch(value);
  } catch {
    // Not a pitch yet: the selects show the fallback, and any choice makes it one.
  }
  const set = (patch: Partial<typeof FALLBACK>) => onChange(formatPitch({ ...pitch, ...patch }));
  const octaves = OCTAVES.includes(pitch.octave) ? OCTAVES : [...OCTAVES, pitch.octave].sort();

  return (
    <fieldset className={className}>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <div className="flex gap-1">
        <select
          aria-label={t('editor.note.name')}
          value={pitch.letter}
          onChange={(event) => set({ letter: event.target.value })}
          className={select}
        >
          {LETTERS.map((letter) => (
            <option key={letter} value={letter}>
              {formatter.note(letter)}
            </option>
          ))}
        </select>
        <select
          aria-label={t('editor.note.accidental')}
          value={pitch.alter}
          onChange={(event) => set({ alter: Number(event.target.value) })}
          className={select}
        >
          {ALTERS.map((option) => (
            <option key={option.alter} value={option.alter}>
              {option.sign} {t(`editor.note.${option.name}`)}
            </option>
          ))}
        </select>
        <select
          aria-label={t('editor.note.octave')}
          value={pitch.octave}
          onChange={(event) => set({ octave: Number(event.target.value) })}
          className={select}
        >
          {octaves.map((octave) => (
            <option key={octave} value={octave}>
              {octave}
            </option>
          ))}
        </select>
      </div>
    </fieldset>
  );
}

interface NoteListPickerProps {
  value: string[];
  onChange: (value: string[]) => void;
  label: string;
  /** The fewest and the most notes the list may hold. */
  min?: number;
  max?: number;
}

/** A list of notes in order: sounded together or one after another, as the field means. */
export function NoteListPicker({ value, onChange, label, min = 0, max = 8 }: NoteListPickerProps) {
  const { t } = useTranslation('music');
  const button =
    'inline-flex h-10 items-center rounded-lg border border-line bg-surface px-3 text-sm hover:bg-sunken disabled:cursor-not-allowed disabled:opacity-40';
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <ol className="flex flex-wrap items-end gap-3">
        {value.map((note, index) => (
          <li key={index} className="flex items-end gap-1">
            <NotePicker
              label={t('editor.notes.item', { number: index + 1 })}
              value={note}
              onChange={(next) => onChange(value.map((old, at) => (at === index ? next : old)))}
            />
            <button
              type="button"
              className={cn(button, 'px-2 text-bad')}
              disabled={value.length <= min}
              aria-label={t('editor.notes.remove', { number: index + 1 })}
              title={t('editor.notes.remove', { number: index + 1 })}
              onClick={() => onChange(value.filter((_, at) => at !== index))}
            >
              ✕
            </button>
          </li>
        ))}
        <li>
          <button
            type="button"
            className={button}
            disabled={value.length >= max}
            onClick={() => onChange([...value, value.at(-1) ?? 'C4'])}
          >
            {t('editor.notes.add')}
          </button>
        </li>
      </ol>
    </fieldset>
  );
}
