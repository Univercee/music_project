import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { PianoKeyboard } from '@/music/keyboard/PianoKeyboard';
import { midiOf } from '@/music/theory/pitch';
import type { Answer, KeyboardResponseSpec } from '@/shared/api/types';

import { revealed, type ResponseProps } from '../types';

function notesOf(answer: Answer | null | undefined): string[] {
  return answer?.kind === 'notes' ? answer.notes : [];
}

/** Answer by pressing piano keys. Spelling does not matter here, only the sound. */
export function KeyboardResponse({
  spec,
  initial,
  onChange,
  disabled,
  result,
}: ResponseProps<KeyboardResponseSpec>) {
  const { t } = useTranslation('exercises');
  const locked = spec.fixed ?? [];
  const lockedMidi = new Set(locked.map((pitch) => midiOf(pitch)));
  const withoutLocked = (notes: string[]) => notes.filter((n) => !lockedMidi.has(midiOf(n)));
  const [selected, setSelected] = useState<string[]>(() => withoutLocked(notesOf(initial)));
  const graded = revealed(result);

  const press = (pitch: string) => {
    let next: string[];
    if (selected.includes(pitch)) next = selected.filter((note) => note !== pitch);
    else if (spec.maxNotes === 1) next = [pitch];
    else if (selected.length + locked.length < spec.maxNotes) next = [...selected, pitch];
    else return;
    setSelected(next);
    onChange(next.length > 0 ? { kind: 'notes', notes: next } : null);
  };

  return (
    <div className="space-y-4">
      <PianoKeyboard
        low={spec.low}
        high={spec.high}
        selected={selected}
        locked={locked}
        mark={graded ? (graded.correct ?? null) : null}
        onPress={press}
        disabled={disabled}
      />
      {disabled ? null : (
        <p className="text-xs text-muted">{t('keyboard.hint', { count: spec.maxNotes })}</p>
      )}
      {graded && graded.correct === false ? (
        <div>
          <p className="mb-2 text-sm font-medium text-muted">{t('feedback.solution')}</p>
          <PianoKeyboard
            low={spec.low}
            high={spec.high}
            selected={withoutLocked(notesOf(graded.solution))}
            locked={locked}
            mark
            disabled
          />
        </div>
      ) : null}
    </div>
  );
}
