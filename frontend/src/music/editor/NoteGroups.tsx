import { useTranslation } from 'react-i18next';

import { cn } from '@/shared/lib/cn';

import { PianoKeyboard } from '../keyboard/PianoKeyboard';
import { midiOf } from '../theory/pitch';

import { NoteListPicker } from './NotePicker';

const button =
  'inline-flex h-10 items-center rounded-lg border border-line bg-surface px-3 text-sm hover:bg-sunken disabled:cursor-not-allowed disabled:opacity-40';

interface NoteGroupsPickerProps {
  /** Groups played one after another; the notes of a group sound together. */
  value: string[][];
  onChange: (value: string[][]) => void;
  label: string;
  max?: number;
}

/** A sequence of sounds: single notes, intervals or chords, one after another. */
export function NoteGroupsPicker({ value, onChange, label, max = 32 }: NoteGroupsPickerProps) {
  const { t } = useTranslation('music');
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <ol className="space-y-3">
        {value.map((group, index) => (
          <li key={index} className="flex flex-wrap items-end gap-3 rounded-xl border border-line p-3">
            <NoteListPicker
              label={t('editor.groups.item', { number: index + 1 })}
              value={group}
              min={1}
              onChange={(next) => onChange(value.map((old, at) => (at === index ? next : old)))}
            />
            <button
              type="button"
              className={cn(button, 'text-bad')}
              disabled={value.length <= 1}
              onClick={() => onChange(value.filter((_, at) => at !== index))}
            >
              {t('editor.groups.remove', { number: index + 1 })}
            </button>
          </li>
        ))}
      </ol>
      <button
        type="button"
        className={cn(button, 'mt-2')}
        disabled={value.length >= max}
        onClick={() => onChange([...value, [value.at(-1)?.[0] ?? 'C4']])}
      >
        {t('editor.groups.add')}
      </button>
    </fieldset>
  );
}

/** Whether two texts are notes, the first not above the second. */
function isRange(low: string, high: string): boolean {
  try {
    return midiOf(low) <= midiOf(high);
  } catch {
    return false;
  }
}

interface KeyboardPickerProps {
  low: string;
  high: string;
  value: string[];
  onChange: (value: string[]) => void;
  label: string;
}

/** Marks keys on a piano: press a key to mark it, press it again to unmark. */
export function KeyboardPicker({ low, high, value, onChange, label }: KeyboardPickerProps) {
  const { t } = useTranslation('music');
  const valid = isRange(low, high);
  const toggle = (pitch: string) => {
    const midi = midiOf(pitch);
    const marked = value.some((key) => midiOf(key) === midi);
    const next = marked ? value.filter((key) => midiOf(key) !== midi) : [...value, pitch];
    onChange(next.sort((a, b) => midiOf(a) - midiOf(b)));
  };
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <p className="mb-2 text-xs text-muted">{t('editor.keys.label')}</p>
      {valid ? <PianoKeyboard low={low} high={high} selected={value} onPress={toggle} /> : null}
      {value.length === 0 ? <p className="mt-1 text-xs text-muted">{t('editor.keys.none')}</p> : null}
    </fieldset>
  );
}
