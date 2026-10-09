import { useEffect, useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import type { LocalizedText } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';

import { useEditorEnv, useReportValidity } from './EditorContext';

const control =
  'w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted';

/**
 * A labelled control. The label names it and the hint describes it, separately,
 * so a screen reader announces the name alone and the hint after it.
 */
function Field({
  id,
  label,
  hint,
  className,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={`${id}-hint`} className="mt-1 text-xs text-muted">
          {hint}
        </p>
      ) : null}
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

export function TextInput({
  label,
  value,
  onChange,
  hint,
  disabled,
  invalid,
  className,
}: TextInputProps) {
  const id = useId();
  return (
    <Field id={id} label={label} hint={hint} className={className}>
      <input
        id={id}
        aria-describedby={hint ? `${id}-hint` : undefined}
        type="text"
        value={value}
        disabled={disabled}
        aria-invalid={invalid || undefined}
        onChange={(event) => onChange(event.target.value)}
        className={cn(control, 'h-10', invalid && 'border-bad', disabled && 'opacity-60')}
      />
    </Field>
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

export function NumberInput({
  label,
  value,
  onChange,
  min,
  max,
  step,
  className,
}: NumberInputProps) {
  const id = useId();
  return (
    <Field id={id} label={label} className={className}>
      <input
        id={id}
        type="number"
        value={Number.isFinite(value) ? value : ''}
        min={min}
        max={max}
        step={step}
        onChange={(event) => onChange(event.target.valueAsNumber)}
        className={cn(control, 'h-10')}
      />
    </Field>
  );
}

interface SelectProps<Value extends string> {
  label: string;
  value: Value;
  options: readonly { value: Value; label: string }[];
  onChange: (value: Value) => void;
  className?: string;
}

export function Select<Value extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: SelectProps<Value>) {
  const id = useId();
  return (
    <Field id={id} label={label} className={className}>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value as Value)}
        className={cn(control, 'h-10')}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </Field>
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
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        aria-describedby={hint ? `${id}-hint` : undefined}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-1 size-4 accent-brand"
      />
      <div>
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        {hint ? (
          <p id={`${id}-hint`} className="text-xs text-muted">
            {hint}
          </p>
        ) : null}
      </div>
    </div>
  );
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
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <div className="space-y-2">
        {locales.map((locale) => {
          const name = `${label} (${locale.toUpperCase()})`;
          const shared = {
            'aria-label': name,
            value: texts[locale] ?? '',
            lang: locale,
            className: control,
          };
          return (
            <div key={locale} className="flex items-start gap-2">
              <span
                aria-hidden
                title={locale === defaultLocale ? name : undefined}
                className={cn(
                  'mt-2 w-9 shrink-0 rounded-md px-1 py-0.5 text-center text-xs font-semibold uppercase',
                  locale === defaultLocale ? 'bg-brand-soft text-brand' : 'bg-sunken text-muted',
                )}
              >
                {locale}
              </span>
              {multiline ? (
                <textarea
                  {...shared}
                  rows={4}
                  onChange={(event) => set(locale, event.target.value)}
                />
              ) : (
                <input
                  {...shared}
                  type="text"
                  onChange={(event) => set(locale, event.target.value)}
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
    <Field id={id} label={label} hint={hint}>
      <textarea
        id={id}
        aria-describedby={hint ? `${id}-hint` : undefined}
        value={state.text}
        rows={rows}
        spellCheck={false}
        aria-invalid={error !== null || undefined}
        onChange={(event) => {
          const text = event.target.value;
          setState((previous) => ({ ...previous, text }));
          const next = parse(text);
          if (next.ok) onChange(next.value);
        }}
        className={cn(control, 'font-mono text-xs leading-relaxed', error && 'border-bad')}
      />
      {error ? (
        <p role="alert" className="mt-1 text-xs text-bad">
          {t('status.invalidJson', { message: error })}
        </p>
      ) : null}
    </Field>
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
