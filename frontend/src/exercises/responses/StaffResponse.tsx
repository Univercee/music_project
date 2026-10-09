import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { StaffInput } from '@/music/notation/StaffInput';
import { midiOf } from '@/music/theory/pitch';
import type { Answer, StaffResponseSpec } from '@/shared/api/types';

import { revealed, type ResponseProps } from '../types';

type Draft = (string | null)[];

function notesOf(answer: Answer | null | undefined): string[] {
  return answer?.kind === 'notes' ? answer.notes : [];
}

function soundingCount(spec: StaffResponseSpec): number {
  return (spec.measures ?? []).flat().filter((value) => !value.rest).length;
}

/** The widget's working state for a saved answer, or an empty one. */
function toDraft(spec: StaffResponseSpec, notes: string[]): Draft {
  const fixed = spec.fixed ?? [];
  if (spec.mode === 'single') return [notes[0] ?? null];
  if (spec.mode === 'chord') {
    const given = new Set(fixed.map((pitch) => midiOf(pitch)));
    return notes.filter((pitch) => !given.has(midiOf(pitch)));
  }
  return Array.from({ length: soundingCount(spec) }, (_, i) => notes[i] ?? fixed[i] ?? null);
}

/** A complete answer, or null while notes are still missing. */
function toAnswer(spec: StaffResponseSpec, draft: Draft): Answer | null {
  const chosen = draft.filter((pitch): pitch is string => pitch !== null);
  if (spec.mode === 'chord') {
    if (chosen.length === 0) return null;
    const notes = [...(spec.fixed ?? []), ...chosen].sort((a, b) => midiOf(a) - midiOf(b));
    return { kind: 'notes', notes };
  }
  if (chosen.length !== draft.length || draft.length === 0) return null;
  return { kind: 'notes', notes: chosen };
}

/** Per-entry verdicts: the server marks every note of a dictation, one verdict otherwise. */
function marksOf(spec: StaffResponseSpec, result: NonNullable<ResponseProps['result']>) {
  const perNote = result.details?.marks;
  if (spec.mode === 'sequence' && Array.isArray(perNote)) return perNote as boolean[];
  return [result.correct ?? null];
}

/** Write the answer as notes on a staff. */
export function StaffResponse({
  spec,
  initial,
  onChange,
  disabled,
  result,
}: ResponseProps<StaffResponseSpec>) {
  const { t } = useTranslation('exercises');
  const [draft, setDraft] = useState<Draft>(() => toDraft(spec, notesOf(initial)));
  const graded = revealed(result);

  const common = {
    mode: spec.mode,
    clef: spec.clef,
    keySignature: spec.key,
    keyAlterations: spec.keyAlterations ?? {},
    time: spec.time,
    fixed: spec.fixed ?? [],
    measures: spec.measures,
    accidentals: spec.accidentals,
  } as const;

  return (
    <div className="space-y-4">
      <StaffInput
        {...common}
        value={draft}
        onChange={(next) => {
          setDraft(next);
          onChange(toAnswer(spec, next));
        }}
        disabled={disabled}
        marks={graded ? marksOf(spec, graded) : undefined}
        label={t('staff.yourAnswer')}
      />
      {graded && graded.correct === false ? (
        <div>
          <p className="mb-2 text-sm font-medium text-muted">{t('feedback.solution')}</p>
          <StaffInput
            {...common}
            value={toDraft(spec, notesOf(graded.solution))}
            onChange={() => undefined}
            disabled
            label={t('feedback.solution')}
          />
        </div>
      ) : null}
    </div>
  );
}
