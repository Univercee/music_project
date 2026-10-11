import { useState } from 'react';

import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { RichText } from '@/music/text/RichText';
import type { ChoiceResponseSpec } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';

import { revealed, type ResponseProps } from '../types';

function selectedOf(answer: ResponseProps['initial']): string[] {
  return answer?.kind === 'choice' ? answer.selected : [];
}

/** Pick one option, or several when the question allows it. */
export function ChoiceResponse({
  spec,
  initial,
  onChange,
  disabled,
  result,
}: ResponseProps<ChoiceResponseSpec>) {
  const formatter = useMusicFormatter();
  const [selected, setSelected] = useState<string[]>(() => selectedOf(initial));
  const graded = revealed(result);
  const correct = new Set(selectedOf(graded?.solution ?? null));

  const toggle = (id: string) => {
    let next: string[];
    if (!spec.multiple) next = [id];
    else next = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id];
    setSelected(next);
    onChange(next.length > 0 ? { kind: 'choice', selected: next } : null);
  };

  return (
    <div
      role={spec.multiple ? 'group' : 'radiogroup'}
      className="grid gap-2 sm:grid-cols-2"
    >
      {spec.options.map((option) => {
        const chosen = selected.includes(option.id);
        const isCorrect = graded ? correct.has(option.id) : null;
        const label = option.music ? formatter.token(option.music) : formatter.text(option.text ?? '');
        const source = option.music ? `{{${option.music}}}` : (option.text ?? '');
        const short = option.music ? formatter.short(option.music) : undefined;
        return (
          <button
            key={option.id}
            type="button"
            role={spec.multiple ? 'checkbox' : 'radio'}
            aria-checked={chosen}
            disabled={disabled}
            onClick={() => toggle(option.id)}
            className={cn(
              'flex min-h-12 items-center justify-between gap-3 rounded-xl border px-4 py-2 text-left',
              'transition-colors disabled:cursor-default',
              isCorrect === true && 'border-ok bg-ok-soft',
              isCorrect === false && chosen && 'border-bad bg-bad-soft',
              isCorrect === null && chosen && 'border-brand bg-brand-soft',
              !chosen && isCorrect !== true && 'border-line bg-surface',
              !disabled && !chosen && 'hover:bg-sunken',
            )}
          >
            <span>
              <RichText text={source} />
              {short && short !== label ? (
                <span className="ml-2 text-sm text-muted">{short}</span>
              ) : null}
            </span>
            {graded ? (
              <span aria-hidden className={cn('font-bold', isCorrect ? 'text-ok' : 'text-bad')}>
                {isCorrect ? '✓' : chosen ? '✗' : ''}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
