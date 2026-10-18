import { useEffect, useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import type { LocalizedText } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { Checkbox as KitCheckbox, Select as KitSelect, TextArea, TextField } from '@/shared/ui/primitives';

import { useEditorEnv, useReportValidity } from './EditorContext';

/**
 * A control whose name is shown above it but which the kit names itself (its Select is
 * a button with a list, named by `aria-label`): the name is shown, and read once.
 */
function Labelled({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div className={className}>
      <span aria-hidden className="mb-1.5 block text-sm font-semibold text-ink">
        {label}
      </span>
      {children}
    </div>
  );
}

interface TextInputProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  hint?: string;
  disabled?: boolean;
  invalid?: boolean;
  className?: string;
}

export function TextInput({ label, value, onChange, hint, disabled, invalid, className }: TextInputProps) {
  return (
    <TextField
      label={label}
      hint={hint}
      type="text"
      value={value}
      disabled={disabled}
      invalid={invalid}
      onChange={(event) => onChange(event.target.value)}
      className={className}
    />
  );
}

interface NumberInputProps {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  className?: string;
}

export function NumberInput({ label, value, onChange, min, max, step, className }: NumberInputProps) {
  return (
    <TextField
      label={label}
      type="number"
      value={Number.isFinite(value) ? value : ''}
      min={min}
      max={max}
      step={step}
      onChange={(event) => onChange(event.target.valueAsNumber)}
      className={className}
    />
  );
}

interface SelectProps<Value extends string> {
  label: string;
  value: Value;
  options: readonly { value: Value; label: string }[];
  onChange: (value: Value) => void;
  className?: string;
}

export function Select<Value extends string>({ label, value, options, onChange, className }: SelectProps<Value>) {
  return (
    <Labelled label={label} className={className}>
      <KitSelect label={label} value={value} options={options} onChange={onChange} fullWidth />
    </Labelled>
  );
}

export function Checkbox({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return <KitCheckbox label={label} hint={hint} checked={checked} onChange={(event) => onChange(event.target.checked)} />;
}

interface LocalizedFieldProps {
  label: string;
  value: LocalizedText | null | undefined;
  onChange: (value: LocalizedText) => void;
  /** A text area (lesson text, in Markdown) instead of a one-line input. */
  multiline?: boolean;
  hint?: string;
}

/**
 * One text in every language of the course, side by side, so translations can be
 * compared while writing. The text's `$key` is passed through untouched: it is how
 * the server recognises an existing text when the draft is saved.
 */
export function LocalizedField({ label, value, onChange, multiline, hint }: LocalizedFieldProps) {
  const { locales, defaultLocale } = useEditorEnv();
  const texts = value?.$t ?? {};

  const set = (locale: string, text: string) => {
    const complete = Object.fromEntries(locales.map((code) => [code, texts[code] ?? '']));
    onChange({ ...value, $t: { ...complete, [locale]: text } });
  };

  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-semibold text-ink">{label}</legend>
      <div className="space-y-2">
        {locales.map((locale) => {
          // Each language's field is named for assistive technology; the code beside it says it on screen.
          const name = `${label} (${locale.toUpperCase()})`;
          return (
            <div key={locale} className="flex items-start gap-2">
              <span
                aria-hidden
                title={locale === defaultLocale ? name : undefined}
                className={cn(
                  'mt-3 w-9 shrink-0 rounded-md px-1 py-0.5 text-center text-xs font-semibold uppercase',
                  locale === defaultLocale ? 'bg-brand-soft text-brand' : 'bg-sunken text-muted',
                )}
              >
                {locale}
              </span>
              {multiline ? (
                <TextArea
                  label={name}
                  hideLabel
                  lang={locale}
                  rows={4}
                  value={texts[locale] ?? ''}
                  onChange={(event) => set(locale, event.target.value)}
                  className="flex-1"
                />
              ) : (
                <TextField
                  label={name}
                  hideLabel
                  lang={locale}
                  type="text"
                  value={texts[locale] ?? ''}
                  onChange={(event) => set(locale, event.target.value)}
                  className="flex-1"
                />
              )}
            </div>
          );
        })}
      </div>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </fieldset>
  );
}

interface JsonFieldProps {
  label: string;
  value: unknown;
  onChange: (value: unknown) => void;
  hint?: string;
  rows?: number;
}

const pretty = (value: unknown) => JSON.stringify(value, null, 2) ?? '';

function parse(text: string): { ok: true; value: unknown } | { ok: false; message: string } {
  try {
    return { ok: true, value: JSON.parse(text) };
  } catch (error) {
    return { ok: false, message: error instanceof Error ? error.message : String(error) };
  }
}

/**
 * Edits a piece of a draft as JSON: music data and exercise settings, whose shapes
 * are too varied for forms. Only text that parses is passed on; while it does not,
 * the draft keeps the last valid value and the editor refuses to save.
 */
export function JsonField({ label, value, onChange, hint, rows = 6 }: JsonFieldProps) {
  const { t } = useTranslation('admin');
  const id = useId();
  const report = useReportValidity();
  const current = pretty(value);
  const [state, setState] = useState({ text: current, shown: current });

  // The value was replaced from outside (a template was applied, the draft reloaded):
  // show it, unless it is simply what the text in the box already says.
  if (state.shown !== current) {
    const typed = parse(state.text);
    const same = typed.ok && pretty(typed.value) === current;
    setState({ text: same ? state.text : current, shown: current });
  }

  const parsed = parse(state.text);
  const error = parsed.ok ? null : parsed.message;

  useEffect(() => {
    report(id, error === null);
    return () => report(id, true);
  }, [report, id, error]);

  return (
    <div>
      <TextArea
        id={id}
        label={label}
        hint={hint}
        value={state.text}
        rows={rows}
        spellCheck={false}
        monospace
        invalid={error !== null}
        onChange={(event) => {
          const text = event.target.value;
          setState((previous) => ({ ...previous, text }));
          const next = parse(text);
          if (next.ok) onChange(next.value);
        }}
      />
      {error ? (
        <p role="alert" className="mt-1 text-xs text-bad">
          {t('status.invalidJson', { message: error })}
        </p>
      ) : null}
    </div>
  );
}

/** Move up, move down and remove: the controls of an item in an ordered list. */
export function ItemControls({
  name,
  index,
  count,
  onMove,
  onRemove,
}: {
  /** What the item is called, for the buttons' accessible names. */
  name: string;
  index: number;
  count: number;
  onMove: (delta: number) => void;
  onRemove?: () => void;
}) {
  const { t } = useTranslation('admin');
  const button =
    'inline-flex size-8 items-center justify-center rounded-lg border border-line bg-surface text-sm hover:bg-sunken disabled:cursor-not-allowed disabled:opacity-40';
  return (
    <span className="flex shrink-0 gap-1">
      <button
        type="button"
        className={button}
        disabled={index === 0}
        aria-label={t('actions.up', { name })}
        title={t('actions.up', { name })}
        onClick={() => onMove(-1)}
      >
        ↑
      </button>
      <button
        type="button"
        className={button}
        disabled={index === count - 1}
        aria-label={t('actions.down', { name })}
        title={t('actions.down', { name })}
        onClick={() => onMove(1)}
      >
        ↓
      </button>
      {onRemove ? (
        <button
          type="button"
          className={cn(button, 'text-bad')}
          aria-label={t('actions.remove', { name })}
          title={t('actions.remove', { name })}
          onClick={onRemove}
        >
          ✕
        </button>
      ) : null}
    </span>
  );
}
